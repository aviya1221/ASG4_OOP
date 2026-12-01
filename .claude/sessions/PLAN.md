# תוכנית עבודה מעודכנת: Ex4 The Amazing Race (אחרי red-team)

## הקשר
המאגר הוא שלד: מסמכי `docs/` עם TODO בלבד, תיקיות `app/` ריקות, `TODO.md` עם 11 שלבים, ושני skills (`lecturer-doc-check`, `frequent-commit`). ה-brief מ-Gemini ([docs/claude_code_mission_brief_red_team_spec.md](docs/claude_code_mission_brief_red_team_spec.md)) עבר red-team, ונוספו עובדות: **הרכב קבוע וידוע מראש.** המסלול קבוע בשלב הראשון, אבל **בתחרות הסופית הוא יהיה שונה או עם מכשולים קטנים בדרך**, ולא בטוח שלא ישנו אותו עוד קודם. לכן אסור להיקשר למסלול של הסרטון. הסרטון: `2026110811251900.mp4` בשורש (60MB, לא ב-git). OpenCV עדיין לא מותקן.

**המטרה הכפולה:** לעבור את Preliminary Gate (2a, 2b) ואת שרשרת המסמכים (שם הציון), וכל שורת קוד ל-Gate היא הבסיס לגרסה המהירה, לא קוד זרוק.

**עיקרון מנחה:** הרכב קבוע, ולכן מודדים אותו פעם אחת ומכיילים. המסלול משתנה, ולכן מכלילים עליו. בסים מגרילים צר סביב הרכב ורחב סביב המסלול.

---

## 1. טבלת החלטות (נקודות 1–12)

| # | נושא | החלטה | נימוק |
|---|---|---|---|
| 1 | BEV | **אימוץ, בשינוי** | הזיהוי נשאר במרחב התמונה (זול). רק ~30 נקודות הקו עוברות `cv2.perspectiveTransform` ל-BEV במטרים, ושם מתאימים את הפולינום. אין warp לתמונה כולה. אותו `CameraModel` משמש גם לרינדור בסים. |
| 2 | Controller גאומטרי | **אימוץ Pure Pursuit** (בשלב 3b) + פרופיל מהירות פיזיקלי. **דחיית Stanley.** | Stanley צריך CTE בציר הקדמי, שהמצלמה לא רואה (blind zone). Pure Pursuit עובד עם נקודת lookahead, וזה בדיוק מה שהמצלמה נותנת. **PD במרחב התמונה הוא התוצר הראשון (3a, עובר Gate 2a)**, ונשאר fallback קבוע. |
| 3 | Randomization | **אימוץ** | רכב: הגרלה צרה (±אי-ודאות מדידה). מסלול: מחולל פרוצדורלי רחב + **מכשולים קטנים** + קבוצת hold-out. |
| 4 | מטריקת כוונון | **אימוץ, בשינוי** | מספר ההקפות שלם ומדורג, ו"יציאה מאפסת" יוצרת צוק ש-Optuna מתקשה איתו. במקום זה: **מרחק עד היציאה הראשונה, נקטע ב-60 שניות** (רציף, וריצה שיצאה בשנייה 55 שווה יותר מריצה שיצאה בשנייה 5). האגרגט: אחוזון 10 על פני מסלולים×זרעים. מדווחים גם הקפות ומספר יציאות. נימוק ב-`docs/07`. |
| 5 | בלימה = גלישה | **אימוץ** | coast-down נכנס ל-System ID ולמודל הסים. נקודת הורדת הגז נגזרת מ-`v² = v_corner² + 2·a_coast·d`. |
| 6 | מושל confidence | **אימוץ** | `speed = v_profile · g(confidence) · h(abs(tracking_err))`, כאשר `g`,`h` ∈ [0,1] יורדות מונוטונית (למשל `g(c)=clip((c-c_min)/(1-c_min),0,1)`, `h(e)=1/(1+err_gain·e)`). זה מאפשר בסיס אגרסיבי במסלול לא מוכר. זול וקריטי ליום הדמו. |
| 7 | Lap memory | **דחייה לשלב stretch אחרי ה-Gate, עם timebox** | המסלול קבוע בתוך מקצה, אז זה אפשרי (odometry מעקומת speed% + קורלציה של חתימת עקמומיות, וחזרה לבקר ריאקטיבי כשההתאמה נכשלת). אבל הרווח לא ידוע עד שנמדוד כמה זמן הולך על האטות. בינתיים: לוגים של κ(s) כבר מהשלב הראשון, כדי שהוספה תהיה זולה. |
| 8 | Latency budget | **אימוץ** | יעד עיבוד 10–15ms. ההשהיה האמיתית בשרשרת השידור. בירור החיבור עם המרצה עובר לשלב 0. Latency compensation היא חלק מובנה ב-Controller (פרמטר `latency_s`, ברירת מחדל 0). |
| 9 | Optuna | **אימוץ** | עד 8 פרמטרים מכווננים (רשימה ב-§4). כל השאר נקבע מפיזיקה או ממדידה. |
| 10 | הסרטון | **אימוץ** | `.gitignore`: `/*.mp4` (רק בשורש) + `data/raw/`. **לא** `*.mp4` גלובלי, כי ה-mp4 ב-`races/` הם תוצר חובה. הסרטון משותף בנפרד. ב-`data/frames/` נשמרים 30–50 PNG מייצגים לבדיקות ול-ground truth. מדיניות ה-mp4 ב-`races/` נשארת פתוחה עד תשובה לשאלה 7. |
| 11 | אפליקציית ווב | **אימוץ** | שלב 5 מקבל אחראי משלו ומתחיל מיד אחרי Gate 2a (צריך stream של overlay). |
| 12 | Timebox | **אימוץ** | מסגרת לכל רכיב (בטבלה למטה). חריגה של יותר מ-50% → חוזרים לגרסה הפשוטה. |

---

## 2. שלבים

הערכות במאמץ של אדם-ימים (א"י). מניח צוות של 2–3 אנשים: מסלול קוד ומסלול מסמכים במקביל.

### שלב 0: תשתית וחסימות (0.5 א"י)
- `.gitignore`: `/*.mp4` + `data/raw/` (לא לגעת ב-`races/`). העברת הסרטון ל-`data/raw/sample_fpv.mp4`, ושיתוף בנפרד (Drive).
- `.venv` + `requirements.txt` (`opencv-python`, `numpy`, `optuna`, `pytest`, `fastapi`, `uvicorn`).
- **מייל למרצה** (שאלות ב-§6): חיבור מצלמה/שליטה, FPS, מידות הרכב, רוחב נתיב פיזי, גובה וזווית המצלמה.
- חלוקת אחראים: Vision+Control, Sim+Benchmark, מסמכים, Web.
- **סיום:** `pip install -r requirements.txt` עובר, ו-`git status` נקי מ-mp4.
- **TODO:** תשתית לכולם.

### שלב 1: ניתוח הסרטון (1 א"י, timebox 1.5)
- `app/vision/inspect_video.py`: רזולוציה, FPS אמיתי (מול timestamps), משך, codec. חילוץ פריימים מייצגים (ישורת, פנייה חדה, סינוור, blur) ל-`data/frames/` ו-`docs/assets/`.
- מדידה: טווחי HSV/LAB של קו אמצע, קווי שוליים ורצפה. שורת horizon / ROI. רוחב נתיב בפיקסלים לכל גובה. אחוז פריימים שבהם כל קו נראה.
- הערכת **נקודת המגוז (vanishing point)** בישורות, לכיול ה-BEV.
- **סיום:** `docs/assets/video_report.md` + PNGs + קובץ `app/vision/config/real.yaml` ראשוני.
- **מקדם:** TODO שלב 3–4 (Sim-to-Real), `docs/05` §Sim-to-Real Risks, `docs/07` §Real Video Calibration.

### שלב 2: מסמכי בסיס (4 א"י, במקביל ל-1, 3 ו-4)
- `README.md` (Problem, Scope, Gate), `docs/02-SoW.md` (D-1..D-7 קיימים, להוסיף Milestones M1–M3 + gantt + סיכונים מ-§5), `docs/03-SRS.md` (REQ/NFR, כולל NFR של latency ≤15ms עיבוד ו-≥20 FPS), `docs/04-use-cases.md`.
- `docs/05`: מועמדים + ADRs (רשימה ב-§3) תוך כדי ה-spikes.
- כל עריכה עוברת `lecturer-doc-check` (`check_docs.py` = 0 שגיאות), וקומיטים קטנים לפי `frequent-commit`.
- **סיום:** 4 המסמכים מלאים, ו-check_docs נקי.
- **TODO:** שלב 1 (שני פריטים) + שלב 2 (שלושה פריטים).

### שלב 3a: Gate 2a מהר, במרחב התמונה (1.5 א"י, timebox 2.5)
המטרה: Gate 2a בטוח ומוקדם, בלי תלות בכיול מצלמה. ה-PD הוא **התוצר הראשון**, לא fallback.
- `app/vision/lane_detector.py`: ROI → מסכה בערוץ יחיד (LAB/HSV) → נקודות ב-6–10 שורות → פולינום מדרגה 2 לכל קו **בפיקסלים** → fallback 3 הקווים → `LaneState` (שדות במרחב התמונה). ה-detector מחזיר נקודות גולמיות, כך ש-3b רק מוסיף transform מעליו.
- `app/vision/lane_filter.py`: alpha-beta + confidence.
- `app/control/pd_image.py`: `PDImageController` (near error + feedforward מ-far, speed לפי עקמומיות בפיקסלים + מושל confidence) → `wheel%`/`speed%`.
- `app/telemetry/overlay.py` + `recorder.py`: קו צהוב, HUD wheel/speed, ms לכל שלב. פלט `original.mp4`, `overlay.mp4`, `telemetry.csv` (`time,frame,wheel,speed`) + `debug.csv` נפרד (ms, κ, confidence, tier).
- `app/run_video.py`: CLI אחד.
- **Ground truth:** `app/tools/label_frames.py` (לחיצה על נקודת המרכז ב-2–3 שורות קבועות), שרץ על 30–50 פריימים מ-`data/frames/` ושומר ל-`data/frames/labels.json`.
- `app/tests/`: `test_detector_gt.py` (רגרסיה מול ה-labels), filter, controller (סימטריה, גבולות 0–100, speed≥0), פורמט CSV.
- **סיום מדיד:** שגיאת מרכז חציונית ≤ X px ו-p95 ≤ Y px מול ה-ground truth (X,Y נקבעים כאחוז מרוחב הנתיב באותה שורה, למשל 5% ו-12%). עיבוד חציוני ≤15ms לפריים. CSV תקין ובאורך מלא. pytest ירוק. → **Gate 2a עבר.**
- **TODO:** 5–6 (vision + control), 9 (recorder), 8 (בדיקות). **docs:** `06` EDD-Vision/Control/Telemetry, `08` TC-001 (רגרסיית ground truth), TC-002 (פורמט CSV), TC-003 (latency).

### שלב 3b: BEV + Pure Pursuit מעל אותו detector (3 א"י, timebox 4, לא חוסם את ה-Gate)
- `app/vision/camera_model.py`: `CameraModel` (K, pitch, height → homography לקרקע). כיול בלי רכב: pitch מתוך שורת ה-horizon או נקודת המגוז, focal מ-FOV משוער או ממידע המרצה, וקנה מידה מרוחב הנתיב הפיזי. אם הרוחב לא ידוע: BEV בקנה מידה יחסי (lane-widths). בדיקת שפיות: בישורות, הקווים ב-BEV צריכים לצאת מקבילים, ורוחב הנתיב קבוע לאורך y.
- ה-detector: נקודות → `perspectiveTransform` → פולינום ב-BEV. `LaneState` מקבל שדות BEV.
- `app/control/pure_pursuit.py`: `L_d = L0 + k_v·v`, פרופיל `v_max=sqrt(a_lat/κ)` + coast-down, מושל confidence, ו-`latency_s` (0 כברירת מחדל).
- `app/control/selector.py`: בחירה בין PP ל-PD לפי קונפיג, ו-fallback אוטומטי ל-PD כש-BEV לא עובר את בדיקת השפיות.
- **סיום:** אותו מבחן ground truth עובר גם דרך הנתיב של BEV. PP נוהג בסים (שלב 4) לפחות כמו PD ב-benchmark.

### שלב 4: Gate 2b, סימולטור + Benchmark + Optuna (6 א"י, timebox 8; מתחיל במקביל ל-3a)
- Spike donkeycar (timebox 0.5 א"י): התקנה + נסיעה אחת. התוצאה ל-ADR-1.
- `app/sim/track_gen.py`: מחולל מסלולים פרוצדורלי (סגמנטים ישרים/קשתות, רוחב, קו מקווקו), רינדור top-down texture (רצפה, תאורה, החזרים), ו-**מכשולים קטנים** (מסתירים קווים, וגם כאלה שתופסים חלק מהנתיב, לפי תשובה לשאלה 10). מסלול "כמו בסרטון" + 3 מסלולים קבועים + hold-out.
- **שני מצבי סים:**
  - **Perception bypass** (`app/sim/bypass.py`): `LaneState` נגזר ישירות מגאומטריית המסלול ומפוזת הרכב, עם רעש, השהיה, נשירת קווים ו-tier מוזרקים (התפלגויות מכוילות מ-`debug.csv` של הסרטון). בלי רינדור ובלי detector: מהיר פי 100 ויותר מזמן אמת. **לכוונון Optuna** של פרמטרי הבקר, כלומר עשרות אלפי ריצות בלילה.
  - **Full render**: רינדור FPV + detector אמיתי. לאימות, ל-hold-out, להקלטות ולדמו.
- `app/sim/render.py`: FPV דרך **אותו `CameraModel`** (warpPerspective מה-top-down) + blur, רעש וגאמה.
- `app/sim/vehicle.py`: bicycle model + FIFO latency + deadzone הגה + עקומת speed% + אינרציה + coast-down, עם פרמטרים מ-`car.yaml` (בינתיים הערכות, ±טווח רחב עד ה-System ID).
- `app/sim/sim_car.py`: `SimCar(CarInterface)` (full render; headless או real-time לדמו).
- `app/training/benchmark.py`: N מסלולים×זרעים, בכל אחד משני המצבים → `BenchmarkResult` (§4).
- `app/training/tune.py`: Optuna על bypass, עד 8 פרמטרים, אובייקטיב לפי §1.4. ה-top-k מאומתים ב-full render וב-hold-out.
- **סיום מדיד:** ב-full render, 0 יציאות על 3 המסלולים ועל ה-hold-out עם latency מוזרק של 100ms. bypass ≥100× מזמן אמת, full ≥10×. פער p10 בין bypass ל-full ≤15% (אחרת לכייל את מודל הרעש). פלט ל-`app/control/config/tuned.yaml`, דוח ב-`races/sim_*`. → **Gate 2b עבר** (כבר עם PD מ-3a. PP מצטרף כשמוכן).
- **TODO:** שלב 3–4 (sim), שלב 7 (benchmark), שלב 9 (מרוצי סים). **docs:** `05` ADR-1, `06` EDD-Sim, `07` כולו.

### שלב 5: אפליקציית ווב (4 א"י, אחראי ייעודי, מתחיל מיד אחרי 3a)
- `app/web/server.py`: FastAPI. MJPEG ל-overlay חי, WebSocket לג'ויסטיק (wheel/speed), כפתורים Start Race 60s / Kill Switch / Record, והורדת bundle.
- `app/web/static/index.html`: עמוד יחיד, touch.
- בהתחלה מחובר ל-`SimCar` ול-`VideoFileCar`, ול-`RealCar` כשיהיה.
- **סיום:** מהטלפון: נהיגה ידנית בסים, הזנקת מקצה אוטונומי, הקלטת bundle מלא.
- **TODO:** שלב 5–6 (web). **docs:** `06` EDD-WebApp, `05` ADR-3.

### אחרי ה-Gate (קבלת הרכב)
| רכיב | א"י | תוכן | סיום |
|---|---|---|---|
| 6a System ID (`app/training/sysid.py`) | 1.5 | צעד הגה → latency (מתזוזת הפריים), deadzone, עקומת speed%→v (מעקב קו בין פריימים), coast-down, זמן תגובה, FPS/jitter אמיתי | `car.yaml` מדוד עם טווחי אי-ודאות |
| 6b `RealCar` + capture thread | 1 | thread לכידה (פריים אחרון בלבד), ערוץ שליטה | latency מקצה לקצה נמדד ומתועד |
| 6c כיול סים + כוונון לילי | 1 | הגרלה צרה סביב `car.yaml` | tuned.yaml חדש, עובר hold-out |
| 6d Latency compensation | 1 | חיזוי פוזה לפי הפקודות שנשלחו ב-`latency_s` האחרון | שיפור מדיד ב-benchmark |
| 6e העלאת מהירות על המסלול האמיתי | 2 | מרוצים מוקלטים ב-`races/` | p10 עקבי, 0 יציאות |
| 6f Lap memory (stretch) | timebox 3 | רק אם 6e מראה שהזמן הולך על האטות | go/no-go לפי benchmark |
| מסמכים 08/10/11 | 4 | STP/STD מלא, תוכנית דמו, סיכום | check_docs נקי |

---

## 3. מיפוי ל-TODO ול-ADRs

**ADRs ב-`docs/05` §Decisions** (קיימים ADR-1..3, להוסיף 4–8):
- ADR-1: סים עצמי (warpPerspective + bicycle) כראשי, donkeycar כאימות.
- ADR-2: Vision: OpenCV קלאסי, זיהוי בתמונה + התאמה ב-BEV של נקודות (מול warp מלא / sliding windows / NN).
- ADR-3: Web: FastAPI + MJPEG + WebSocket.
- ADR-4: Controller: Pure Pursuit + פרופיל פיזיקלי (מול PD במרחב תמונה, Stanley).
- ADR-5: Randomization צר לרכב / רחב למסלול + מטריקת p10-distance.
- ADR-6: Latency compensation מובנית.
- ADR-7: Lap memory: נדחה, ומה התנאים להפעלה.
- ADR-8: אחסון וידאו (gitignore + PNGs).

| שלב | פריטי TODO.md | מסמכים |
|---|---|---|
| 0 | — (תשתית) | README §Configuration |
| 1 | 3–4 (Sim-to-Real) | 05 Risks, 07 Real Video Calibration |
| 2 | 1 (×2), 2 (×3) | README, 02, 03, 04, 05 |
| 3a | 5–6 vision+control, 8 tests, 9 recorder | 06 EDD-Vision/Control/Telemetry, 08 TC-001..003 |
| 3b | 5–6 control | 05 ADR-2, ADR-4; 06 Algorithms |
| 4 | 3–4 sim, 7 (×2), 9 races | 05 ADR-1, 06 EDD-Sim, 07 |
| 5 | 5–6 web | 06 EDD-WebApp, 05 ADR-3 |
| אחרי | 7, 8, 9, 10, 11 | 07, 08, 10, 11 |

---

## 4. ממשקים מרכזיים

```python
@dataclass(frozen=True)
class LaneState:
    t: float                      # capture timestamp (s)
    center_poly: np.ndarray       # BEV, x(y)=a*y^2+b*y+c, meters (or lane-widths)
    left_poly: np.ndarray | None
    right_poly: np.ndarray | None
    lane_width: float             # filtered
    lateral_err: float            # at near lookahead
    heading_err: float            # rad
    curvature_ahead: np.ndarray   # κ at fixed distances, for speed profile + lap memory log
    visible: tuple[bool, bool, bool]  # left, center, right
    fallback_tier: int            # 0..3
    confidence: float             # 0..1

class CarInterface(Protocol):
    def get_frame(self) -> tuple[np.ndarray, float, int]: ...  # frame, timestamp, frame_idx (newest only)
    def set_control(self, wheel: float, speed: float) -> None: ...  # wheel 0..100 (50=straight), speed 0..100
    def stop(self) -> None: ...
# Implementations: VideoFileCar, SimCar, RealCar
```

**`ControllerConfig`** (YAML). כוונון Optuna (≤8): `L0`, `k_v`, `a_lat_max`, `v_max`, `conf_gain`, `err_gain`, `steer_gain`, `filter_alpha`. מקובעים ממדידה או פיזיקה: `wheelbase`, `latency_s`, `steer_deadzone`, `speed_curve`, `a_coast`, `max_wheel_deflection`.

**`BenchmarkResult`** (JSON בכל `races/<id>/summary.json`):
`{config_hash, sim_mode: "bypass"|"full"|"real", track_id, seed, duration_s, distance_to_first_exit_m, distance_total_m, laps, exits, first_exit_t, max_abs_cte, mean_abs_cte, lap_times[], proc_ms_p50, proc_ms_p95, fps}`. האגרגט מחזיר `p10_distance_to_first_exit` (האובייקטיב), `total_exits`, `holdout_p10` ו-`bypass_vs_full_gap`.

---

## 5. סיכונים ומיטיגציה
| ID | סיכון | מיטיגציה |
|---|---|---|
| R-1 | כיול BEV שגוי בלי רכב | ה-Gate לא תלוי בו (3a במרחב התמונה). selector חוזר ל-PD כשבדיקת השפיות נכשלת. כיול מחדש ב-6a. |
| R-10 | מכשולים קטנים בתחרות הסופית | מכשולים בסים מהשלב הראשון, detector עמיד להסתרת קווים (fallback tiers + filter), ומושל confidence שמאט. אם צריך לעקוף מכשולים: offset צדדי ל-PP (stretch, לפי תשובה לשאלה 10). |
| R-11 | overfitting למסלול של הסרטון | כל הכוונון על מסלולים פרוצדורליים. המסלול "כמו בסרטון" הוא רק אחד מהם. |
| R-12 | פער bypass ↔ full render | אימות top-k ב-full, ומדידת `bypass_vs_full_gap` כשער. |
| R-2 | latency אמיתי גבוה (שידור דרך טלפון/WiFi, 100–300ms) | בירור בשלב 0, latency מוזרק בסים כבר בשלב 4, ו-6d. |
| R-3 | מסלול לא מוכר ביום הדמו | מחולל מסלולים + hold-out, מושל confidence, ו-preset שמרני מוכן כגיבוי. |
| R-4 | תאורה/רצפה שונה בכיתה | ספי צבע אדפטיביים (נרמול לפי הרצפה), כיול מהיר של `real.yaml` בתחילת הדמו (סקריפט של 30 שניות). |
| R-5 | פער sim-to-real בדינמיקה | System ID ל-`car.yaml`, הגרלה צרה, ואימות מול הקלטות אמיתיות. |
| R-6 | תשתית המהירות אוכלת את זמן המסמכים | timeboxes, ומסלול מסמכים עם אחראי נפרד. ה-Gate קודם. |
| R-7 | overfitting של Optuna לסים | hold-out, ≤8 פרמטרים, p10 ולא ממוצע. |
| R-8 | קווים מקווקווים / blur גורמים לאובדן confidence | fallback tiers + filter + האטה אוטומטית. |
| R-9 | קבצי וידאו גדולים ב-`races/` | ראו שאלה 7. |

---

## 6. שאלות פתוחות
**למרצה (עדיין פתוח, בטיוטת המייל):**
1. איך המצלמה (FPV על הרכב) מתחברת למחשב? רזולוציה ו-FPS?
2. ערוץ השליטה: פרוטוקול, קצב פקודות, האם `wheel` רציף או מדורג?
3. מידות הרכב (wheelbase), גובה המצלמה וזווית ה-pitch, FOV? רוחב הנתיב והקווים הפיזי?

**לשאול לקראת ההגשה:**
7. האם ה-mp4 ב-`races/` חייבים להיות ב-git, או שמותר קישור חיצוני/גרסה מוקטנת?

**נענה (תשובות המשתמש, 2026-12-01):**
- **קו אמצע (4):** תמיד מקווקו, כמו בסרטון.
- **מסלול (5):** המסלול בסרטון הוא מסלול העבודה בתקופה הקרובה, וכנראה גם מסלול התחרות.
- **הקפה (5):** חזרה לנקודת ההתחלה אחרי סיבוב שלם.
- **יציאה מהנתיב (5, הגדרה זמנית):** שני הגלגלים הקדמיים, או שני הגלגלים האחוריים, עוברים את קו השוליים.
- **הקפות ניסיון (6):** יהיו הרבה הקפות ניסיון לפני התחרות.
- **מכשולים (10):** עוד אין מפרט. בהמשך יהיה צריך לעקוף אותם, ופגיעה = נגיעה באובייקט על המסלול.
- **שינוי מסלול (11):** אחרי שהבסיס עובד עוברים להכללה. המטרה: לנסוע על כל מסלול עם שוליים וקו אמצע, או לפחות עם אחד מהם.

**לצוות:**
8. כמה אנשים, ומי לוקח איזה מסלול?
9. מה התאריך של ה-Gate ושל הדמו? (כדי לקבע תאריכים ל-M1–M3 ב-SoW)

## אימות
- `python .claude/skills/lecturer-doc-check/scripts/check_docs.py` = 0 שגיאות לפני כל קומיט מסמכים.
- `pytest app/tests` ירוק בכל שלב.
- קריטריוני הסיום המדידים של כל שלב (למעלה) הם ה-acceptance ב-`docs/02` §Acceptance Criteria ומקורות ל-TC ב-`docs/08`.
