"""Video capture for the real car in a separate process (S13).

Why a process: PyAV's native decoder corrupted the heap in-process (S13a: 19.0.2 and 18.1.1 crashed in
every 205 s soak once frames were kept; 16.1.0 passed 6/6). Even on the pinned version, decode must not
share memory with the control / kill path: if the worker dies, frames stop, the session's frame watchdog
(REQ-05, 500 ms) sends neutral and `FrameSource` restarts the worker.

Worker: UDP receive -> `Reassembler` -> wait for SPS/IDR -> PyAV h264, `thread_count=1` (no frame threading:
it would hold frames back, S13a: AUTO = 320 ms) -> BGR -> shared memory.
Shared memory: an int64 header, two slot headers and two frame slots. The writer fills slot `seq % 2`
between `begin = seq` and `end = seq`, then publishes `latest = seq`; the reader copies the slot and accepts
it only if `begin == end == seq` afterwards (seqlock). The reader never blocks the writer or waits on it.
Timestamps are `time.perf_counter_ns()`, which is system-wide (QPC on Windows), so both processes agree.
"""
from __future__ import annotations

import multiprocessing as mp
import os
import select
import socket
import time
from dataclasses import asdict
from multiprocessing import shared_memory

import numpy as np

from app.real.config import LinkConfig
from app.real.protocol import SPS_START, Reassembler, open_packet, video_start_packet

MAX_H, MAX_W = 1080, 1920
SLOT_BYTES = MAX_H * MAX_W * 3
H_LATEST, H_DECODED, H_INCOMPLETE, H_LATE, H_DEC_ERR, H_BEAT, H_RX, H_PID = range(8)
N_HEAD = 16
S_BEGIN, S_END, S_TRX, S_TDEC, S_FIDX, S_CTS, S_H, S_W = range(8)
N_SLOT = 8
HEAD_BYTES = (N_HEAD + 2 * N_SLOT) * 8


def _views(buf):
    head = np.ndarray((N_HEAD,), np.int64, buf, 0)
    slots = np.ndarray((2, N_SLOT), np.int64, buf, N_HEAD * 8)
    data = [np.ndarray((SLOT_BYTES,), np.uint8, buf, HEAD_BYTES + k * SLOT_BYTES) for k in (0, 1)]
    return head, slots, data


def worker_main(shm_name: str, link: dict, stop) -> None:   # pragma: no cover  (runs in the child process)
    import av

    cfg = LinkConfig(**link)
    shm = shared_memory.SharedMemory(name=shm_name)
    head, slots, data = _views(shm.buf)
    head[H_PID] = os.getpid()
    vid = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    vid.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8 << 20)
    vid.bind(("0.0.0.0", cfg.video_port))
    vid.setblocking(False)
    cmd = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    cmd.bind(("0.0.0.0", cfg.local_cmd_port))
    car = (cfg.car_ip, cfg.car_cmd_port)
    start_pkt = video_start_packet(cfg.video_port)
    parent = mp.parent_process()

    def new_ctx():
        c = av.CodecContext.create("h264", "r")
        c.thread_count = 1
        return c

    ctx, synced, seq = new_ctx(), False, int(head[H_LATEST])   # a restarted worker continues the sequence
    rs = Reassembler()
    next_start = 0.0
    next_parent = time.perf_counter() + 0.5
    try:
        try:
            cmd.sendto(open_packet(), car)
        except OSError:
            pass
        while not stop.is_set():
            now = time.perf_counter()
            head[H_BEAT] = time.perf_counter_ns()
            if now >= next_start:
                try:
                    cmd.sendto(start_pkt, car)
                except OSError:
                    pass                                   # no route yet (WiFi joining): retry in 1 s
                next_start = now + 1.0
            if now >= next_parent:
                if parent is not None and not parent.is_alive():
                    break                                  # parent crashed: free the ports
                next_parent = now + 0.5
            r, _, _ = select.select([vid], [], [], 0.005)
            if not r:
                continue
            while True:
                try:
                    pkt = vid.recv(65535)
                except (BlockingIOError, ConnectionResetError):
                    break
                done = rs.push(pkt)
                if done is None:
                    continue
                fidx, cts, au = done
                t_rx = time.perf_counter_ns()
                head[H_RX] += 1
                if not synced:
                    if SPS_START not in au[:256]:
                        continue                           # decoder starts at an SPS/IDR frame
                    synced = True
                try:
                    out = ctx.decode(av.Packet(au))
                except av.error.FFmpegError:
                    head[H_DEC_ERR] += 1
                    ctx, synced = new_ctx(), False         # resync at the next IDR (1 s GOP)
                    continue
                for fr in out:
                    img = fr.to_ndarray(format="bgr24")
                    h, w = img.shape[:2]
                    if h > MAX_H or w > MAX_W:
                        head[H_DEC_ERR] += 1
                        continue
                    seq += 1
                    k = seq % 2
                    slots[k, S_BEGIN] = seq
                    data[k][:h * w * 3] = img.reshape(-1)
                    slots[k, S_TRX], slots[k, S_TDEC] = t_rx, time.perf_counter_ns()
                    slots[k, S_FIDX], slots[k, S_CTS], slots[k, S_H], slots[k, S_W] = fidx, cts, h, w
                    slots[k, S_END] = seq
                    head[H_LATEST] = seq
                    head[H_DECODED] += 1
                del out
            head[H_INCOMPLETE], head[H_LATE] = rs.incomplete, rs.late
    finally:
        vid.close()
        cmd.close()
        del head, slots, data
        shm.close()


class FrameSource:
    """Main-process side: starts / restarts the worker and reads the newest frame without blocking."""

    def __init__(self, link: LinkConfig, start: bool = True):
        self.link = link
        self._ctx = mp.get_context("spawn")
        self.shm = shared_memory.SharedMemory(create=True, size=HEAD_BYTES + 2 * SLOT_BYTES)
        self.head, self.slots, self.data = _views(self.shm.buf)
        self.head[:] = 0
        self.slots[:] = 0
        self.proc: mp.Process | None = None
        self._stop = None
        self.restarts = 0
        self.last_seq = 0
        self._started_wall = 0.0
        self._closed = False
        if start:
            self.start()

    def start(self) -> None:
        self._stop = self._ctx.Event()
        self.proc = self._ctx.Process(target=worker_main, args=(self.shm.name, asdict(self.link), self._stop),
                                      name="realcar-capture", daemon=True)
        self.proc.start()
        self._started_wall = time.perf_counter()

    def _kill_worker(self) -> None:
        if self.proc is None:
            return
        self._stop.set()
        self.proc.join(1.0)
        if self.proc.is_alive():
            self.proc.terminate()
            self.proc.join(1.0)
        self.proc = None

    def check(self) -> bool:
        """Restart a dead worker, or one that has produced no frame for `frame_restart_s` (only after it
        once streamed, so a car that is off does not cause a restart loop every few seconds).
        Returns True if it restarted."""
        if self._closed:
            return False
        dead = self.proc is None or not self.proc.is_alive()
        stalled = False
        latest = int(self.head[H_LATEST])
        if latest > 0 and not dead:
            k = latest % 2
            age = (time.perf_counter_ns() - int(self.slots[k, S_TDEC])) / 1e9
            stalled = age > self.link.frame_restart_s and time.perf_counter() - self._started_wall > self.link.frame_restart_s
        if dead or stalled:
            self._kill_worker()
            self.start()
            self.restarts += 1
            return True
        return False

    def latest_seq(self) -> int:
        return self.last_seq if self._closed else int(self.head[H_LATEST])

    def read(self, out: np.ndarray | None = None):
        """Newest frame not returned before: (frame BGR copy, t_rx s, t_dec s, frame_idx, seq) or None."""
        if self._closed:
            return None
        for _ in range(3):
            seq = int(self.head[H_LATEST])
            if seq == 0 or seq == self.last_seq:
                return None
            k = seq % 2
            h, w = int(self.slots[k, S_H]), int(self.slots[k, S_W])
            if int(self.slots[k, S_END]) != seq or h <= 0 or w <= 0:
                continue
            img = np.array(self.data[k][:h * w * 3]).reshape(h, w, 3)
            t_rx, t_dec, fidx = int(self.slots[k, S_TRX]), int(self.slots[k, S_TDEC]), int(self.slots[k, S_FIDX])
            if int(self.slots[k, S_BEGIN]) == seq and int(self.slots[k, S_END]) == seq:
                self.last_seq = seq
                return img, t_rx / 1e9, t_dec / 1e9, fidx, seq
        return None                                        # writer lapped us twice: take the next one

    def counters(self) -> dict:
        if self._closed:
            return dict(self._final, worker_alive=False)       # frozen at close (stats after stop)
        h = self.head
        return {"decoded": int(h[H_DECODED]), "rx_frames": int(h[H_RX]), "incomplete": int(h[H_INCOMPLETE]),
                "late": int(h[H_LATE]), "decode_errors": int(h[H_DEC_ERR]), "worker_restarts": self.restarts,
                "worker_alive": bool(self.proc is not None and self.proc.is_alive())}

    def close(self) -> None:
        if self._closed:
            return
        self._kill_worker()
        self._final = self.counters()
        self._closed = True
        del self.head, self.slots, self.data
        self.shm.close()
        try:
            self.shm.unlink()
        except FileNotFoundError:
            pass
