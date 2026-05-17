import tkinter as tk
from tkinter import messagebox
import threading
import time
import ctypes
import mss
import numpy as np
import pydirectinput
import keyboard
import random

# 속도 최적화: pydirectinput의 기본 지연시간 제거
pydirectinput.PAUSE = 0

# DPI 인식 설정 (고해상도 모니터 대응)
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except:
    ctypes.windll.user32.SetProcessDPIAware()

class RegionSelector:
    def __init__(self, callback):
        self.callback = callback
        self.overlay = tk.Toplevel()
        self.overlay.attributes("-fullscreen", True, "-alpha", 0.3, "-topmost", True)
        self.overlay.overrideredirect(True)
        self.canvas = tk.Canvas(self.overlay, cursor="cross", bg="black", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.start_x = self.start_y = 0
        self.rect = None

    def on_press(self, e): self.start_x, self.start_y = e.x, e.y
    def on_drag(self, e):
        if self.rect: self.canvas.delete(self.rect)
        self.rect = self.canvas.create_rectangle(self.start_x, self.start_y, e.x, e.y, outline="red", width=2)
    def on_release(self, e):
        x1, y1, x2, y2 = min(self.start_x, e.x), min(self.start_y, e.y), max(self.start_x, e.x), max(self.start_y, e.y)
        self.overlay.destroy()
        if x2 - x1 > 1: self.callback(x1, y1, x2, y2)

class BlinkPotionBot:
    def __init__(self, root):
        self.root = root
        self.root.title("HP 깜빡임 감지기")
        self.root.geometry("400x550")
        self.root.attributes("-topmost", True)

        self.region = None
        self.running = False
        self.last_potion_time = 0
        self.prev_avg_color = None
        
        # --- UI 구성 ---
        tk.Button(root, text="▣ HP 감시 영역 선택", command=self.select_region, bg="#2980b9", fg="white", font=("Arial", 11, "bold"), height=2).pack(fill="x", padx=30, pady=10)
        self.status_label = tk.Label(root, text="상태: 영역 미지정", fg="red")
        self.status_label.pack()

        # 물약 키 설정
        tk.Label(root, text="1. 물약 단축키 입력:", font=("Arial", 10, "bold")).pack(pady=(15, 0))
        tk.Label(root, text="(pageup, pagedown, home, end, insert, delete 등)", font=("Arial", 8), fg="#666").pack()
        self.key_entry = tk.Entry(root, justify='center', font=("Arial", 12), width=15)
        self.key_entry.pack(pady=5)
        self.key_entry.insert(0, "pageup")

        # 쿨타임 설정
        tk.Label(root, text="2. 물약 재사용 대기시간 (초):", font=("Arial", 10, "bold")).pack(pady=(15, 0))
        tk.Label(root, text="(피격 무적시간 고려 1.5~2.0 권장)", font=("Arial", 8), fg="#666").pack()
        self.cooldown_entry = tk.Entry(root, justify='center', font=("Arial", 12), width=15)
        self.cooldown_entry.pack(pady=5)
        self.cooldown_entry.insert(0, "2.0")

        # 시작 버튼
        self.start_btn = tk.Button(root, text="▶ 자동 감지 시작 (L-Ctrl+F12)", command=self.toggle_running, bg="#27ae60", fg="white", font=("Arial", 13, "bold"), height=2)
        self.start_btn.pack(fill="x", padx=30, pady=25)

        self.log_label = tk.Label(root, text="로그: 대기 중...", font=("Consolas", 9))
        self.log_label.pack()

        # 전역 핫키 등록 (왼쪽 컨트롤 + F12)
        keyboard.add_hotkey('left ctrl+f12', self.toggle_running)

    def select_region(self):
        self.root.withdraw()
        time.sleep(0.3)
        RegionSelector(self.on_region_selected)

    def on_region_selected(self, x1, y1, x2, y2):
        self.region = {"left": x1, "top": y1, "width": x2-x1, "height": y2-y1}
        self.status_label.config(text=f"영역 지정됨: ({x1}, {y1})", fg="blue")
        self.root.deiconify()

    def toggle_running(self):
        if not self.region:
            self.root.after(0, lambda: self.log_label.config(text="오류: 영역을 먼저 선택하세요!", fg="red"))
            return
        
        self.running = not self.running
        if self.running:
            self.start_btn.config(text="⏹ 감지 중지 (L-Ctrl+F12)", bg="#c0392b")
            self.log_label.config(text="로그: 감지 시작됨", fg="black")
            threading.Thread(target=self.main_loop, daemon=True).start()
        else:
            self.start_btn.config(text="▶ 자동 감지 시작 (L-Ctrl+F12)", bg="#27ae60")
            self.log_label.config(text="로그: 감지 중지됨", fg="black")

    def main_loop(self):
        with mss.mss() as sct:
            while self.running:
                shot = sct.grab(self.region)
                img = np.array(shot)
                current_avg = np.mean(img)
                
                if self.prev_avg_color is not None:
                    diff = abs(current_avg - self.prev_avg_color)
                    # 깜빡임 감지 임계값 (단순 감소와 구별하기 위해 15 이상 차이날 때만)
                    if diff > 15: 
                        self.use_potion()

                self.prev_avg_color = current_avg
                time.sleep(0.01) # 10ms 주기 (성능 무리 없음)

    def use_potion(self):
        now = time.time()
        
        try:
            cooldown = float(self.cooldown_entry.get())
            potion_key = self.key_entry.get().lower().strip()
        except:
            cooldown = 2.0
            potion_key = "pageup"

        if now - self.last_potion_time > cooldown:
            try:
                # --- 운영자 로그 분석 회피용 랜덤 지연 (0.1초 ~ 0.25초) ---
                delay = random.uniform(0.1, 0.25)
                time.sleep(delay)
                
                # 키 입력
                pydirectinput.keyDown(potion_key)
                pydirectinput.keyUp(potion_key)
                
                self.last_potion_time = time.time()
                self.log_label.config(text=f"로그: [{time.strftime('%H:%M:%S')}] {potion_key.upper()} 사용 (지연: {delay:.2f}s)")
            except Exception as e:
                self.log_label.config(text=f"오류: 키 명칭 확인 ({potion_key})")
            
            # 물약 사용 후 이전 색상 초기화 (연속 감지 방지)
            self.prev_avg_color = None

if __name__ == "__main__":
    root = tk.Tk()
    app = BlinkPotionBot(root)
    root.mainloop()