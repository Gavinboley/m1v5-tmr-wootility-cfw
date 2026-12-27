import ctypes, time
u32 = ctypes.windll.user32
def stuck():
    return [vk for vk in range(8, 255) if (u32.GetAsyncKeyState(vk) & 0x8000) and vk not in (160,161,162,163,164,165)]
before = stuck()
print("STUCK BEFORE:", before, flush=True)
for vk in before:
    u32.keybd_event(vk, 0, 2, 0)  # KEYEVENTF_KEYUP
time.sleep(0.05)
print("STUCK AFTER :", stuck(), flush=True)
