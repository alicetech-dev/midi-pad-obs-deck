# Efectos chiptune estilo SNES/Game Boy para los pads (wav 44.1 kHz)
import numpy as np, wave, os
SR = 44100
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sfx")

def sq(f, d, duty=0.5, vol=0.35):
    t = np.arange(int(SR * d)) / SR
    w = np.where((t * f) % 1 < duty, 1.0, -1.0) * vol
    env = np.minimum(1, np.linspace(1, 0, len(t)) * 4)  # cola corta
    return w * env

def guardar(nombre, x):
    x = np.clip(x, -1, 1)
    with wave.open(os.path.join(OUT, nombre), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())

# moneda: dos notas rápidas
guardar("moneda.wav", np.concatenate([sq(988, 0.07, 0.5), sq(1319, 0.35, 0.5)]))
# power-up: barrido ascendente en arpegio
notas = [262, 330, 392, 523, 659, 784, 1047, 1319, 1568, 2093]
guardar("powerup.wav", np.concatenate([sq(f, 0.045, 0.25) for f in notas] + [sq(2093, 0.25, 0.25)]))
# fanfarria de victoria
fan = [(523, .12), (523, .12), (523, .12), (523, .36), (415, .36), (466, .36), (523, .2), (466, .1), (523, .7)]
guardar("fanfarria.wav", np.concatenate([sq(f, d, 0.5, 0.3) for f, d in fan]))
print("ok:", sorted(os.listdir(OUT)))
