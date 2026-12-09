"""
╔══════════════════════════════════════════════════════════════╗
║         QC INSPECTOR PRO - Bearing & Pipe Cleanliness        ║
║         Powered by OpenRouter AI (FREE) + OpenCV             ║
╚══════════════════════════════════════════════════════════════╝

Install:   pip install opencv-python pillow numpy requests
Run:       python qc_inspector.py

SPACE = Scan | G = Grid | S = Save | Q = Quit
"""

# ── ALL IMPORTS ──────────────────────────────────────────────
import cv2
import base64
import json
import numpy as np
import threading
import requests
import serial          # pip install pyserial
import serial.tools.list_ports
from datetime import datetime
from PIL import Image
import time
import board
import busio
from adafruit_pca9685 import PCA9685
from adafruit_motor import servo

# ─────────────────────────────────────────────────────────────
#  CONFIGURATION  ← Sirf yahan apni key daalo
# ─────────────────────────────────────────────────────────────

OPENROUTER_API_KEY = "YOUR_OPENROUTER_API_KEY"   # ← openrouter.ai se key lo (FREE)
# MODEL              = "openrouter/free"
MODEL              = "nvidia/nemotron-nano-12b-v2-vl:free"
CAMERA_INDEX       = "https://10.148.55.111:8080/video"
WINDOW_TITLE       = "QC Inspector Pro — OpenRouter AI"
FRAME_WIDTH        = 1280
FRAME_HEIGHT       = 720
HISTORY_MAX        = 10

# ── ARDUINO SERIAL CONFIG ─────────────────────────────────────
#  Windows pe: "COM3", "COM4" etc.
#  Linux/Mac pe: "/dev/ttyUSB0" ya "/dev/ttyACM0"
# ARDUINO_PORT = "COM5"   # ← Apna Arduino port yahan likhein
# ARDUINO_BAUD = 9600

# Colors (BGR)
CLR_BG       = (15,  18,  22)
CLR_APPROVED = (80, 200,  80)
CLR_REJECTED = (60,  60, 220)
CLR_AMBER    = (40, 160, 240)
CLR_WHITE    = (230, 235, 240)
CLR_GRAY     = (100, 110, 120)
CLR_PANEL    = (22,  28,  35)
CLR_BORDER   = (45,  55,  65)
CLR_DARK     = (10,  13,  18)
CLR_METAL    = (180, 180, 220)   # Silver-blue for METAL
CLR_NONMETAL = (80,  180, 255)   # Orange for NON-METAL

# ─────────────────────────────────────────────────────────────
#  STATE
# ─────────────────────────────────────────────────────────────

class AppState:
    def __init__(self):
        self.scanning       = False
        self.last_result    = None
        self.history        = []
        self.scan_count     = 0
        self.approved_count = 0
        self.rejected_count = 0
        self.status_msg     = "Press SPACE to scan"
        self.anim_t         = 0.0
        self.show_grid      = True
        
        # --- ROBOTIC ARM SETUP ---
        try:
            i2c = busio.I2C(board.SCL, board.SDA)
            self.pca = PCA9685(i2c)
            self.pca.frequency = 50  
            
            # 6 Motors ka setup (Channels 0 se 5 tak)
            self.servo_base        = servo.Servo(self.pca.channels[0], min_pulse=600, max_pulse=2300)
            self.servo_shoulder    = servo.Servo(self.pca.channels[1], min_pulse=600, max_pulse=2300)
            self.servo_elbow       = servo.Servo(self.pca.channels[2], min_pulse=600, max_pulse=2300)
            self.servo_wrist_pitch = servo.Servo(self.pca.channels[3], min_pulse=600, max_pulse=2300) # Wrist Up/Down
            self.servo_wrist_roll  = servo.Servo(self.pca.channels[4], min_pulse=600, max_pulse=2300) # Wrist Rotate
            self.servo_gripper     = servo.Servo(self.pca.channels[5], min_pulse=500, max_pulse=2500) # Panja
            
            print("[ARM] PCA9685 Connected. 6 Motors ready.")
            self.move_to_home()
            
        except Exception as e:
            self.pca = None
            print(f"[ARM ERROR] Check I2C connection: {e}")
    
    def smooth_move(self, servo_obj, target_angle, step=1, delay=0.015):
        """Servo ko smoothly target angle tak move karta hai."""
        if not self.pca: return
        
        # Agar servo pehli baar on ho raha hai, to current angle None hota hai
        if servo_obj.angle is None:
            servo_obj.angle = target_angle
            time.sleep(0.5)
            return

        current_angle = int(servo_obj.angle)
        target = int(target_angle)
        
        if current_angle == target:
            return
            
        # Pata karo ki angle badhana hai (+) ya ghatana hai (-)
        step_dir = step if target > current_angle else -step
        
        # Dheere-dheere angle change karo
        for angle in range(current_angle, target + step_dir, step_dir):
            # Angle hamesha 0 se 180 ke beech hona chahiye
            valid_angle = max(0, min(180, angle))
            servo_obj.angle = valid_angle
            time.sleep(delay) # Yahan se speed control hogi (bada number = slow)
            
        # Ensure motor exactly target par ruk jaye
        servo_obj.angle = target_angle

    def move_to_home(self):
        if not self.pca: return
        
        # Power supply par achanak load na pade isliye thoda delay de rahe hain
        # self.servo_base.angle = 90
        # time.sleep(0.5)
        
        # self.servo_shoulder.angle = 90
        # time.sleep(0.5)
        
        # self.servo_elbow.angle = 130
        # time.sleep(0.5)
        
        # self.servo_wrist_pitch.angle = 60
        # time.sleep(0.5)
        
        # self.servo_wrist_roll.angle = 30
        # time.sleep(0.5)
        
        # self.servo_gripper.angle = 10 # Gripper open
        # time.sleep(0.5)

        self.smooth_move(self.servo_base, 90)
        self.smooth_move(self.servo_shoulder, 90)
        self.smooth_move(self.servo_elbow, 130)
        self.smooth_move(self.servo_wrist_pitch, 60)
        self.smooth_move(self.servo_wrist_roll, 30)
        self.smooth_move(self.servo_gripper, 10)

    def process_object(self, is_clean):
        if not self.pca: return
        
        # 1. Pick Object 
        # self.servo_wrist_pitch.angle = 45 # Wrist ko set karein
        # self.servo_wrist_roll.angle = 90  # Gripper ko sidha rakhein
        
        # self.servo_shoulder.angle = 70  # Arm down
        # self.servo_elbow.angle = 130     
        # time.sleep(0.5)
        # self.servo_gripper.angle= 30 # Close
        # time.sleep(0.5)
        # self.servo_shoulder.angle = 90  # Arm up
        # time.sleep(0.5)
        
        # # 2. Sort Object
        # if is_clean:
        #     self.servo_base.angle = 0  # CLEAN BOX
        # else:
        #     self.servo_base.angle = 180 # DIRTY BOX
        # time.sleep(1)
        
        # # 3. Drop Object
        # self.servo_gripper.angle = 10    # Gripper open
        # time.sleep(0.5)
        
        # # 4. Back to Home
        # self.move_to_home()

        # 1. Pick Object 
        self.smooth_move(self.servo_wrist_pitch, 45) 
        self.smooth_move(self.servo_wrist_roll, 90)  
        
        self.smooth_move(self.servo_shoulder, 70) 
        self.smooth_move(self.servo_elbow, 130)      
        self.smooth_move(self.servo_gripper, 30) # Gripper Close
        
        self.smooth_move(self.servo_shoulder, 90) # Arm up
        
        # 2. Sort Object
        if is_clean:
            self.smooth_move(self.servo_base, 0)   # CLEAN BOX
        else:
            self.smooth_move(self.servo_base, 180) # DIRTY BOX
        
        # 3. Drop Object
        self.smooth_move(self.servo_gripper, 10)  # Gripper open
        
        # 4. Back to Home
        self.move_to_home()

state = AppState()

# ─────────────────────────────────────────────────────────────
#  PROMPT  ← Metal/Non-Metal detection added
# ─────────────────────────────────────────────────────────────

PROMPT = """You are a quality control AI for industrial parts inspection.

Analyze the image and:
1. Detect if a BEARING or ELBOW PIPE is visible
2. Assess its cleanliness condition
3. Determine if the material is METAL or NON-METAL

For cleanliness check for: dirt, dust, rust, corrosion, oil/grease stains, damage, foreign particles.

For material detection:
- METAL: steel, iron, aluminum, brass, copper, stainless steel, cast iron
- NON-METAL: plastic, PVC, rubber, ceramic, composite, wood, glass

Respond ONLY with raw JSON (no markdown, no extra text):
{
  "object_detected": true or false,
  "object_type": "bearing" or "elbow_pipe" or "other" or "none",
  "material": "metal" or "non-metal",
  "material_detail": "e.g. stainless steel or PVC plastic",
  "is_clean": true or false,
  "verdict": "APPROVED" or "NOT APPROVED",
  "confidence": <integer 0-100>,
  "cleanliness_score": <integer 0-100>,
  "issues": ["list of issues found, empty array if clean"],
  "reason": "One sentence explaining the verdict."
}"""

# ─────────────────────────────────────────────────────────────
#  AI ANALYSIS — OpenRouter
# ─────────────────────────────────────────────────────────────

def analyze_frame(frame: np.ndarray) -> dict:
    """Send frame to OpenRouter and get JSON result."""

    _, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 88])
    b64_image = base64.b64encode(buffer).decode("utf-8")

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type":  "application/json"
    }

    payload = {
        "model": MODEL,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text",      "text": PROMPT},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_image}"}}
            ]
        }]
    }

    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers = headers,
        json    = payload,
        timeout = 30
    )

    if response.status_code != 200:
        raise Exception(f"API Error {response.status_code}: {response.text[:200]}")

    data     = response.json()
    raw_text = data["choices"][0]["message"]["content"]
    raw_text = raw_text.strip().replace("```json", "").replace("```", "").strip()

    return json.loads(raw_text)

# ─────────────────────────────────────────────────────────────
#  DRAW HELPERS
# ─────────────────────────────────────────────────────────────

def txt(img, text, pos, scale=0.5, color=CLR_WHITE, thick=1, bold=False):
    f = cv2.FONT_HERSHEY_SIMPLEX
    if bold:
        cv2.putText(img, text, pos, f, scale, (0,0,0), thick+2, cv2.LINE_AA)
    cv2.putText(img, text, pos, f, scale, color, thick, cv2.LINE_AA)


def rnd_rect(img, p1, p2, color, r=8):
    x1,y1 = p1; x2,y2 = p2
    cv2.rectangle(img, (x1+r,y1), (x2-r,y2), color, -1)
    cv2.rectangle(img, (x1,y1+r), (x2,y2-r), color, -1)
    for cx,cy in [(x1+r,y1+r),(x2-r,y1+r),(x1+r,y2-r),(x2-r,y2-r)]:
        cv2.circle(img, (cx,cy), r, color, -1)


def prog_bar(img, x, y, w, h, val, color, r=3):
    rnd_rect(img, (x,y), (x+w,y+h), CLR_BORDER, r)
    if val > 0:
        fw = max(int(w*val/100), r*2)
        rnd_rect(img, (x,y), (x+fw,y+h), color, r)


def brackets(img, x, y, w, h, color, sz=28, thick=2):
    for pts in [
        [(x,y+sz),    (x,y),    (x+sz,y)],
        [(x+w-sz,y),  (x+w,y),  (x+w,y+sz)],
        [(x,y+h-sz),  (x,y+h),  (x+sz,y+h)],
        [(x+w-sz,y+h),(x+w,y+h),(x+w,y+h-sz)],
    ]:
        cv2.polylines(img, [np.array(pts,dtype=np.int32)], False, color, thick, cv2.LINE_AA)


def scan_anim(img, x, y, w, h, t):
    sy = int(y + (h-20)*abs(np.sin(t*np.pi)))
    ov = img.copy()
    cv2.line(ov, (x,sy), (x+w,sy), CLR_AMBER, 1)
    cv2.addWeighted(ov, 0.6, img, 0.4, 0, img)

# ─────────────────────────────────────────────────────────────
#  UI RENDERER
# ─────────────────────────────────────────────────────────────

def build_ui(cam_frame: np.ndarray) -> np.ndarray:
    H, W = 720, 1280
    canvas = np.zeros((H,W,3), dtype=np.uint8)
    canvas[:] = CLR_BG

    # TOP BAR
    cv2.rectangle(canvas, (0,0), (W,48), CLR_PANEL, -1)
    cv2.line(canvas, (0,48), (W,48), CLR_BORDER, 1)
    txt(canvas, "QC INSPECTOR PRO", (16,30), 0.65, CLR_AMBER, 2, True)
    txt(canvas, "Bearing & Pipe Cleanliness  |  OpenRouter AI (FREE)", (265,30), 0.42, CLR_GRAY)
    txt(canvas, f"Total:{state.scan_count}",    (W-330,20), 0.42, CLR_GRAY)
    txt(canvas, f"OK:{state.approved_count}",   (W-240,20), 0.42, CLR_APPROVED)
    txt(canvas, f"FAIL:{state.rejected_count}", (W-165,20), 0.42, CLR_REJECTED)
    txt(canvas, datetime.now().strftime("%H:%M:%S"), (W-75,30), 0.45, CLR_GRAY)

    # CAMERA FEED
    cx, cy, cw, ch = 12, 58, 840, 600
    canvas[cy:cy+ch, cx:cx+cw] = cv2.resize(cam_frame, (cw,ch))

    r  = state.last_result
    bc = (CLR_APPROVED if (r and r.get("is_clean"))
          else CLR_REJECTED if (r and r.get("object_detected") and not r.get("is_clean"))
          else CLR_AMBER)

    bx,by,bw,bh = cx+120, cy+80, cw-240, ch-160
    brackets(canvas, bx, by, bw, bh, bc)

    if state.scanning:
        scan_anim(canvas, bx, by, bw, bh, state.anim_t)
        state.anim_t += 0.04

    cv2.rectangle(canvas, (cx,cy), (cx+cw,cy+ch), CLR_BORDER, 1)
    cv2.rectangle(canvas, (cx+6,cy+6), (cx+112,cy+24), CLR_DARK, -1)
    txt(canvas, "CAM-01  LIVE", (cx+12,cy+19), 0.38, CLR_AMBER)

    if state.scanning:
        cv2.rectangle(canvas, (cx+6,cy+28), (cx+145,cy+46), CLR_DARK, -1)
        txt(canvas, "AI ANALYZING...", (cx+12,cy+42), 0.38, (80,200,255))

    # Status bar
    cv2.rectangle(canvas, (cx,cy+ch+2), (cx+cw,cy+ch+36), CLR_PANEL, -1)
    cv2.rectangle(canvas, (cx,cy+ch+2), (cx+cw,cy+ch+36), CLR_BORDER, 1)
    txt(canvas, state.status_msg, (cx+14,cy+ch+24), 0.45, CLR_WHITE)
    txt(canvas, "SPACE=Scan  G=Grid  S=Save  Q=Quit", (cx+cw-238,cy+ch+24), 0.38, CLR_GRAY)

    # Grid
    if state.show_grid:
        for i in range(1,3):
            cv2.line(canvas, (cx+i*(cw//3),cy), (cx+i*(cw//3),cy+ch), CLR_BORDER, 1)
            cv2.line(canvas, (cx,cy+i*(ch//3)), (cx+cw,cy+i*(ch//3)), CLR_BORDER, 1)

    # ── RIGHT PANEL ──────────────────────────────────────────
    px, pw, py = cx+cw+12, W-(cx+cw+12)-8, 58

    # ─ Result Card ─
    rh = 265   # taller card for material row
    cv2.rectangle(canvas, (px,py), (px+pw,py+rh), CLR_PANEL, -1)
    cv2.rectangle(canvas, (px,py), (px+pw,py+rh), CLR_BORDER, 1)
    cv2.rectangle(canvas, (px,py), (px+pw,py+26), CLR_DARK,  -1)
    txt(canvas, "INSPECTION RESULT", (px+10,py+17), 0.4, CLR_GRAY)

    if state.scanning:
        txt(canvas, "ANALYZING", (px+pw//2-58,py+100), 0.72, CLR_AMBER, 2, True)
        txt(canvas, "AI processing...", (px+pw//2-55,py+126), 0.38, CLR_GRAY)

    elif r is None:
        txt(canvas, "AWAITING", (px+pw//2-50,py+100), 0.68, CLR_BORDER, 2)
        txt(canvas, "SCAN",     (px+pw//2-25,py+128), 0.68, CLR_BORDER, 2)

    elif not r.get("object_detected") or r.get("object_type") in ("none","other"):
        txt(canvas, "NO OBJECT",  (px+10,py+90),  0.6, CLR_AMBER, 2, True)
        txt(canvas, "Place bearing or", (px+10,py+116), 0.38, CLR_GRAY)
        txt(canvas, "elbow pipe in frame", (px+10,py+134), 0.38, CLR_GRAY)

    else:
        clean    = r.get("is_clean", False)
        material = r.get("material", "metal").lower()
        mat_det  = r.get("material_detail", "").title()
        is_metal = material == "metal"

        vc   = CLR_APPROVED if clean else CLR_REJECTED
        vt   = "APPROVED"   if clean else "NOT APPROVED"
        icon = "+"          if clean else "x"
        mc   = CLR_METAL if is_metal else CLR_NONMETAL
        ml   = "METAL"   if is_metal else "NON-METAL"

        # ── Verdict box ──
        cv2.rectangle(canvas, (px+8,py+32), (px+pw-8,py+80), CLR_DARK, -1)
        cv2.rectangle(canvas, (px+8,py+32), (px+pw-8,py+80), vc, 1)
        txt(canvas, icon, (px+18,py+67), 1.0, vc, 2, True)
        txt(canvas, vt,   (px+44,py+67), 0.7, vc, 2, True)

        # ── Material badge (below verdict) ──
        mat_text = f"{ml}  |  {mat_det}" if mat_det else ml
        badge_w  = min(len(mat_text)*9 + 20, pw-16)
        cv2.rectangle(canvas, (px+8,py+84), (px+pw-8,py+110), CLR_DARK, -1)
        cv2.rectangle(canvas, (px+8,py+84), (px+pw-8,py+110), mc, 1)

        # Metal icon indicator
        if is_metal:
            # Draw small gear-like circle for metal
            cv2.circle(canvas, (px+22,py+97), 7, mc, -1)
            cv2.circle(canvas, (px+22,py+97), 4, CLR_DARK, -1)
        else:
            # Draw small plastic-like square for non-metal
            cv2.rectangle(canvas, (px+16,py+91), (px+28,py+103), mc, -1)
            cv2.rectangle(canvas, (px+18,py+93), (px+26,py+101), CLR_DARK, -1)

        txt(canvas, ml,      (px+38, py+102), 0.5, mc, 2, True)
        if mat_det:
            txt(canvas, f"({mat_det})", (px+38+len(ml)*10, py+102), 0.35, (mc[0]//2+50, mc[1]//2+50, mc[2]//2+50))

        # ── Reason text ──
        words = r.get("reason","").split()
        line, lines = "", []
        for w in words:
            t2 = (line+" "+w).strip()
            if len(t2) > 28: lines.append(line); line = w
            else: line = t2
        if line: lines.append(line)
        for i,ln in enumerate(lines[:2]):
            txt(canvas, ln, (px+8,py+120+i*15), 0.34, (175,180,192))

        # ── Confidence bar ──
        conf  = r.get("confidence", 0)
        bar_y = py + 158
        txt(canvas, "CONFIDENCE",  (px+8,     bar_y-2), 0.33, CLR_GRAY)
        txt(canvas, f"{conf}%",    (px+pw-40, bar_y-2), 0.33, CLR_WHITE)
        prog_bar(canvas, px+8, bar_y+3, pw-16, 6, conf, vc)

        # ── Cleanliness bar ──
        cs    = r.get("cleanliness_score", 0)
        bar_y2 = py + 178
        sc    = CLR_APPROVED if cs>=70 else CLR_AMBER if cs>=40 else CLR_REJECTED
        txt(canvas, "CLEANLINESS", (px+8,     bar_y2-2), 0.33, CLR_GRAY)
        txt(canvas, f"{cs}%",      (px+pw-40, bar_y2-2), 0.33, CLR_WHITE)
        prog_bar(canvas, px+8, bar_y2+3, pw-16, 6, cs, sc)

    # ─ Details Card ─
    dy, dh = py+rh+8, 185
    cv2.rectangle(canvas, (px,dy), (px+pw,dy+dh), CLR_PANEL, -1)
    cv2.rectangle(canvas, (px,dy), (px+pw,dy+dh), CLR_BORDER, 1)
    cv2.rectangle(canvas, (px,dy), (px+pw,dy+26),  CLR_DARK,  -1)
    txt(canvas, "ANALYSIS DETAILS", (px+10,dy+17), 0.4, CLR_GRAY)

    def drow(label, val, i, vc=CLR_WHITE):
        ry = dy+38+i*28
        cv2.line(canvas, (px+8,ry+13), (px+pw-8,ry+13), CLR_BORDER, 1)
        txt(canvas, label, (px+10,ry+10), 0.35, CLR_GRAY)
        v = str(val)
        txt(canvas, v, (px+pw-8-len(v)*8, ry+10), 0.35, vc)

    if r and r.get("object_detected") and r.get("object_type") not in ("none","other"):
        issues   = r.get("issues", [])
        material = r.get("material","—").upper()
        mat_c    = CLR_METAL if material == "METAL" else CLR_NONMETAL

        drow("OBJECT TYPE",  r.get("object_type","—").replace("_"," ").upper(), 0, CLR_AMBER)
        drow("MATERIAL",     material, 1, mat_c)
        drow("CLEAN STATUS", "CLEAN" if r.get("is_clean") else "DIRTY", 2,
             CLR_APPROVED if r.get("is_clean") else CLR_REJECTED)
        drow("ISSUES FOUND", str(len(issues)), 3,
             CLR_REJECTED if issues else CLR_APPROVED)
        for i,issue in enumerate(issues[:1]):
            txt(canvas, f"  - {issue[:32]}", (px+10,dy+152+i*16), 0.30, (145,115,115))
    else:
        for i,(l,v) in enumerate([("OBJECT TYPE","—"),("MATERIAL","—"),("CLEAN STATUS","—"),("ISSUES","—")]):
            drow(l, v, i, CLR_GRAY)

    # ─ History Card ─
    hy2 = dy+dh+8
    hh  = H-hy2-8
    if hh > 40:
        cv2.rectangle(canvas, (px,hy2), (px+pw,hy2+hh), CLR_PANEL, -1)
        cv2.rectangle(canvas, (px,hy2), (px+pw,hy2+hh), CLR_BORDER, 1)
        cv2.rectangle(canvas, (px,hy2), (px+pw,hy2+26),  CLR_DARK,  -1)
        txt(canvas, "SCAN HISTORY", (px+10,hy2+17), 0.4, CLR_GRAY)
        txt(canvas, f"[{len(state.history)}]", (px+pw-36,hy2+17), 0.38, CLR_AMBER)
        for i,h in enumerate(state.history):
            y0 = hy2+36+i*22
            if y0+18 > hy2+hh: break
            dc = CLR_APPROVED if h["ok"] else CLR_REJECTED
            mc2 = CLR_METAL if h.get("metal") else CLR_NONMETAL
            cv2.circle(canvas, (px+14,y0+6), 4, dc, -1)
            txt(canvas, h["label"][:20], (px+24,y0+10), 0.31, (175,180,192))
            # Small material tag
            mtag = "M" if h.get("metal") else "NM"
            txt(canvas, mtag, (px+pw-52,y0+10), 0.28, mc2)
            txt(canvas, h["time"], (px+pw-36,y0+10), 0.28, CLR_GRAY)

    return canvas

# ─────────────────────────────────────────────────────────────
#  SCAN THREAD
# ─────────────────────────────────────────────────────────────

def do_scan(frame: np.ndarray):
    state.scanning   = True
    state.status_msg = "AI analyzing... Hold object steady"

    try:
        result = analyze_frame(frame)
        state.last_result = result
        state.scan_count += 1

        obj_type = result.get("object_type", "none")
        material = result.get("material", "metal").lower()
        is_metal = material == "metal"

        if result.get("object_detected") and obj_type not in ("none","other"):
            clean = result.get("is_clean", False)
            if clean:
                state.approved_count += 1
                state.status_msg = "APPROVED — Object is clean"
                state.process_object(is_clean=True)  # <-- CLEAN BOX MEIN DALEGA
            else:
                state.rejected_count += 1
                state.status_msg = "NOT APPROVED — Object needs cleaning"
                state.process_object(is_clean=False) # <-- DIRTY BOX MEIN DALEGA

            lbl = obj_type.replace("_"," ").title()
            mat_lbl = "Metal" if is_metal else "Non-Metal"
            state.history.insert(0, {
                "ok":    clean,
                "metal": is_metal,
                "label": f"{lbl} [{mat_lbl}]",
                "time":  datetime.now().strftime("%H:%M:%S")
            })
            if len(state.history) > HISTORY_MAX:
                state.history.pop()

            print("\n" + "="*56)
            print(f"  SCAN #{state.scan_count}  |  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            print("="*56)
            print(f"  Object      : {obj_type.replace('_',' ').upper()}")
            print(f"  Material    : {material.upper()} ({result.get('material_detail','')})")
            print(f"  Verdict     : {result.get('verdict','—')}")
            print(f"  Cleanliness : {result.get('cleanliness_score','—')}%")
            print(f"  Confidence  : {result.get('confidence','—')}%")
            issues = result.get("issues", [])
            print(f"  Issues      : {', '.join(issues) if issues else 'None'}")
            print(f"  Reason      : {result.get('reason','—')}")
            print("="*56+"\n")
        else:
            state.status_msg = "No bearing or pipe detected — try again"

    except json.JSONDecodeError as e:
        state.last_result = None
        state.status_msg  = "Parse error — try again"
        print(f"[ERROR] JSON: {e}")
    except requests.exceptions.ConnectionError:
        state.last_result = None
        state.status_msg  = "No internet — check connection"
        print("[ERROR] Cannot connect to OpenRouter API")
    except Exception as e:
        err = str(e)
        state.last_result = None
        if "401" in err or "api key" in err.lower():
            state.status_msg = "Invalid API Key — check OPENROUTER_API_KEY"
        elif "429" in err:
            state.status_msg = "Rate limit — wait 1 min and retry"
        else:
            state.status_msg = f"Error: {err[:55]}"
        print(f"[ERROR] {err}")
    finally:
        state.scanning = False
        state.anim_t   = 0.0

# ─────────────────────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────────────────────

def main():
    print("="*56)
    print("  QC INSPECTOR PRO — OpenRouter AI Edition")
    print("="*56)
    api_ok = (OPENROUTER_API_KEY != "sk-or-APNI-KEY-YAHAN-DAALO"
              and len(OPENROUTER_API_KEY) > 15)
    print(f"  Camera  : {CAMERA_INDEX}")
    print(f"  API Key : {'SET' if api_ok else 'NOT SET — update OPENROUTER_API_KEY'}")
    print(f"  Model   : {MODEL}")
    print()
    print("  SPACE  → Scan")
    print("  G      → Toggle grid")
    print("  S      → Save PNG")
    print("  Q/ESC  → Quit")
    print("="*56+"\n")

    if not api_ok:
        print("WARNING: OPENROUTER_API_KEY set nahi hai!")
        print("1. https://openrouter.ai par jao")
        print("2. Free account banao")
        print('3. API key copy karo aur line 27 pe paste karo\n')

    cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        print(f"[ERROR] Camera {CAMERA_INDEX} nahi khula — CAMERA_INDEX badlo (0,1,2)")
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  FRAME_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
    cap.set(cv2.CAP_PROP_FPS, 30)

    cv2.namedWindow(WINDOW_TITLE, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(WINDOW_TITLE, 1280, 720)

    last_frame = np.zeros((480,640,3), dtype=np.uint8)
    pending    = None

    while True:
        ret, frame = cap.read()
        if ret:
            last_frame = frame.copy()

        cv2.imshow(WINDOW_TITLE, build_ui(last_frame))

        if pending is not None and not state.scanning:
            threading.Thread(target=do_scan, args=(pending,), daemon=True).start()
            pending = None

        key = cv2.waitKey(1) & 0xFF

        if key in (ord('q'), 27):
            break
        elif key == ord(' '):
            if not state.scanning:
                pending = last_frame.copy()
                state.status_msg = "Queued for AI analysis..."
            else:
                print("[INFO] Scan in progress...")
        elif key == ord('g'):
            state.show_grid = not state.show_grid
        elif key == ord('s'):
            fname = f"capture_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            cv2.imwrite(fname, last_frame)
            state.status_msg = f"Saved: {fname}"
            print(f"[INFO] Saved: {fname}")

    cap.release()
    cv2.destroyAllWindows()
    if hasattr(state, 'arduino') and state.arduino and state.arduino.is_open:
        state.arduino.close()
        print("[ARDUINO] Serial connection closed.")
    print(f"\n[INFO] Done — Total:{state.scan_count} OK:{state.approved_count} Fail:{state.rejected_count}")


if __name__ == "__main__":
    main()
