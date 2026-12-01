"""Read .claude/sessions/ROADMAP.md and print the next session card plus the prompt to paste.

Usage: python .claude/skills/session-handoff/scripts/next_session.py [--done S<n>]
  --done S<n>   treat card S<n> as finished (useful before the ROADMAP is updated)
"""
import argparse
import re
import sys
from pathlib import Path

ROADMAP = Path(__file__).resolve().parents[3] / "sessions" / "ROADMAP.md"
CARD_RE = re.compile(r"^### (S\d+): (.+?) (⬜|🔄|✅|⏸)(.*)$")
STATUS = {"⬜": "todo", "🔄": "in_progress", "✅": "done", "⏸": "blocked"}


def parse(text):
    cards = {}
    for line in text.splitlines():
        m = CARD_RE.match(line.strip())
        if not m:
            continue
        cid, title, emoji, rest = m.groups()
        hard = []
        paren = re.search(r"\((.*?)\)", rest)
        if paren:
            note = paren.group(1)
            # "best after" is a soft preference, not a dependency
            hard_part = re.sub(r"best after[^;]*", "", note)
            hard = re.findall(r"S\d+", hard_part.split("can run")[0])
        cards[cid] = {"title": title.strip(), "status": STATUS[emoji], "needs": hard}
    order_sec = text.split("## Recommended order", 1)
    order = re.findall(r"S\d+", order_sec[1]) if len(order_sec) == 2 else []
    order = list(dict.fromkeys(order + sorted(cards, key=lambda c: int(c[1:]))))
    return cards, order


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--done", action="append", default=[])
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # Windows console default is cp1255/cp1252
    if not ROADMAP.exists():
        sys.exit(f"ROADMAP not found: {ROADMAP}")
    cards, order = parse(ROADMAP.read_text(encoding="utf-8"))
    for cid in args.done:
        if cid in cards:
            cards[cid]["status"] = "done"

    def ready(cid):
        c = cards[cid]
        return c["status"] == "todo" and all(cards.get(d, {}).get("status") == "done" for d in c["needs"])

    in_prog = [c for c in order if c in cards and cards[c]["status"] == "in_progress"]
    blocked = [c for c in order if c in cards and cards[c]["status"] == "blocked"]
    ready_list = [c for c in order if c in cards and ready(c)]

    print(f"Done: {', '.join(c for c in order if cards.get(c, {}).get('status') == 'done') or '-'}")
    if in_prog:
        print(f"In progress: {', '.join(in_prog)}")
    if blocked:
        print(f"Waiting on lecturer: {', '.join(blocked)}")
    if not ready_list:
        print("NEXT: none of the Track A cards is ready (or everything is done). Check Track B / blocked cards.")
        return
    nxt = ready_list[0]
    print(f"NEXT: {nxt} - {cards[nxt]['title']}")
    others = ready_list[1:4]
    if others:
        print("Also ready: " + ", ".join(f"{c} ({cards[c]['title']})" for c in others))
    print("\nPROMPT:")
    print(f"Read .claude/sessions/ROADMAP.md and do card {nxt} only. "
          f"Read only the files listed in the card's \"Read\" field and the Handoffs of the cards it depends on.")


if __name__ == "__main__":
    main()
