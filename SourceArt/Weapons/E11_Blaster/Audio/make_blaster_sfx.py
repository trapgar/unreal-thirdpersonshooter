"""Synthesizes three blaster-fire sound options as 48 kHz, 16-bit mono WAVs next to this script.

Needs numpy (Blender's bundled Python has it). Run from Blender:
    exec(open(r"<this file>").read())
or any Python with numpy:  python make_blaster_sfx.py

  A  SFX_Blaster_Fire_A_WireZap   dispersive "wire" zap: a hyperbolic down-chirp with inharmonic partials and a
                                  few quieter repeats, like a struck tensioned cable. Bright, ringing, ~0.45 s.
  B  SFX_Blaster_Fire_B_Pew       tight arcade "pew": a fast exponential sweep, soft-clipped, with a little FM
                                  wobble and a low body thump. Short and punchy, ~0.22 s.
  C  SFX_Blaster_Fire_C_HeavyBolt heavier shot: two layered sweeps, a noise crack, a sub thump, saturation and a
                                  short metallic ring on the tone. ~0.6 s.

C is the E11's sound. SFX_Blaster_Fire_C_HeavyBolt_02..04 are alternate takes of it, for the MetaSound to pick from at
random: the same shot with a different noise crack and small changes to the sweeps and layer balance, level-matched to
the first take.

Every option is deterministic (fixed seeds), peak-normalised to -1 dBFS, with a short fade out.
"""
import math
import os
import wave

import numpy as np

SR = 48000
OUT_DIR = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else \
    r"E:/source/repos/.unreal/ThirdPersonShooter5_8/SourceArt/Weapons/E11_Blaster/Audio"


def t_axis(seconds):
    return np.arange(int(SR * seconds)) / SR


def sweep_phase(freq):
    """Phase (radians) of an oscillator following the per-sample frequency array."""
    return 2 * np.pi * np.cumsum(freq) / SR


def env_ad(t, attack, decay):
    """Linear attack, exponential decay (decay = time constant in s)."""
    a = np.clip(t / max(attack, 1e-6), 0, 1)
    return a * np.exp(-np.maximum(t - attack, 0) / decay)


def one_pole_lp(x, cutoff):
    a = math.exp(-2 * math.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):
        acc = (1 - a) * v + a * acc
        y[i] = acc
    return y


def bandpass(x, lo, hi):
    return one_pole_lp(x, hi) - one_pole_lp(x, lo)


def comb_tail(x, delays_ms, feedback, mix):
    """A few parallel feedback combs: a cheap metallic room/barrel resonance."""
    out = np.zeros(len(x) + int(SR * 0.6))
    out[:len(x)] = x
    wet = np.zeros_like(out)
    for d_ms in delays_ms:
        d = int(SR * d_ms / 1000)
        buf = np.zeros_like(out)
        buf[:len(x)] = x
        for i in range(d, len(buf)):
            buf[i] += feedback * buf[i - d]
        wet += buf
    wet /= len(delays_ms)
    return (1 - mix) * out + mix * wet


def finish(x, fade_ms=25):
    n = int(SR * fade_ms / 1000)
    x = x.copy()
    x[-n:] *= np.linspace(1, 0, n) ** 2
    x -= np.mean(x)                                  # no DC offset
    return x / np.max(np.abs(x)) * 10 ** (-1 / 20)   # -1 dBFS peak


def write_wav(name, x):
    path = os.path.join(OUT_DIR, name + ".wav")
    pcm = np.clip(np.round(x * 32767), -32768, 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return path


# ---------------------------------------------------------------------------------------- A: dispersive wire zap
def option_a():
    rng = np.random.default_rng(11)
    t = t_axis(0.45)
    out = np.zeros_like(t)
    # main chirp + two quieter repeats (the "ringing wire" re-strikes), each a hyperbolic down-sweep
    for start, gain, f0 in ((0.0, 1.0, 4200.0), (0.045, 0.45, 3600.0), (0.11, 0.22, 3000.0)):
        tt = np.maximum(t - start, 0)
        on = (t >= start).astype(float)
        f = 170 + f0 / (1 + 38 * tt)                        # fast fall at first, then slowing: dispersive
        ph = sweep_phase(f * on)
        partials = np.sin(ph) + 0.45 * np.sin(2.01 * ph + 0.3) + 0.22 * np.sin(3.03 * ph + 1.1)
        out += gain * on * partials * env_ad(tt, 0.0015, 0.11)
    click = rng.standard_normal(len(t)) * env_ad(t, 0.0003, 0.004)
    out += 0.35 * bandpass(click, 1500, 9000)
    return finish(np.tanh(1.4 * out))


# ---------------------------------------------------------------------------------------- B: tight "pew"
def option_b():
    t = t_axis(0.22)
    f = 2200 * (380 / 2200) ** (t / 0.16)                   # exponential 2.2 kHz -> 380 Hz over 160 ms
    f = f * (1 + 0.035 * np.sin(2 * np.pi * 42 * t))        # small FM wobble
    ph = sweep_phase(f)
    tone = np.sin(ph) + 0.3 * np.sin(2 * ph) + 0.12 * np.sin(3 * ph)
    tone *= env_ad(t, 0.002, 0.07)
    thump = np.sin(sweep_phase(140 * (70 / 140) ** (t / 0.08))) * env_ad(t, 0.001, 0.03)
    return finish(np.tanh(2.2 * (tone + 0.5 * thump)), fade_ms=20)


# ---------------------------------------------------------------------------------------- C: heavy bolt
def option_c(seed=7, tune=1.0, speed=1.0, crack_gain=0.45, sub_gain=0.9, tail_scale=1.0):
    """The defaults are the original take. tune scales the sweeps' pitch, speed how fast they fall."""
    rng = np.random.default_rng(seed)
    t = t_axis(0.32)
    hi = np.sin(sweep_phase(tune * 3000 * (600 / 3000) ** (t * speed / 0.12))) * env_ad(t, 0.001, 0.05)
    lo_f = tune * 1200 * (150 / 1200) ** (t * speed / 0.2)
    lo_ph = sweep_phase(lo_f)
    lo = (np.sin(lo_ph) + 0.5 * np.sin(2 * lo_ph + 0.5)) * env_ad(t, 0.002, 0.09)
    crack = bandpass(rng.standard_normal(len(t)), 800, 7000) * env_ad(t, 0.0005, 0.012)
    sub = np.sin(sweep_phase(85 * (45 / 85) ** (t / 0.15))) * env_ad(t, 0.002, 0.07)
    # only the tonal sweeps feed the metallic tail (through it, the crack smeared into a wash and the sub rang on)
    tonal = np.tanh(1.8 * (0.55 * hi + 0.9 * lo))
    tail = comb_tail(tonal, delays_ms=[d * tail_scale for d in (23.1, 29.7, 37.3, 41.9)], feedback=0.5, mix=1.0)
    tail = tail - one_pole_lp(tail, 250)                    # keep the tail out of the lows
    dry = np.tanh(1.1 * (0.7 * hi + 1.0 * lo + crack_gain * crack + sub_gain * sub))
    out = np.zeros(int(SR * 0.6))
    out[:len(dry)] += dry
    out += 0.3 * tail[:len(out)]
    return finish(one_pole_lp(out, 9000), fade_ms=60)


# Alternate takes: kept subtle, since the MetaSound adds its own random pitch shift on top.
C_TAKES = {
    "02": dict(seed=21, tune=1.03, speed=1.07, crack_gain=0.52, sub_gain=0.85, tail_scale=1.06),
    "03": dict(seed=33, tune=0.97, speed=0.94, crack_gain=0.40, sub_gain=0.98, tail_scale=0.95),
    "04": dict(seed=48, tune=1.015, speed=0.97, crack_gain=0.58, sub_gain=0.92, tail_scale=1.11),
}


def rms(x):
    return np.sqrt(np.mean(x ** 2))


def match_level(x, reference):
    """Scales x to the reference's loudness, without going over its -1 dBFS peak."""
    return x * min(rms(reference) / rms(x), 10 ** (-1 / 20) / np.max(np.abs(x)))


def describe(x):
    """Duration, peak, RMS (dBFS) and the dominant frequency in the first and last third of the loud part."""
    loud = np.nonzero(np.abs(x) > 0.05)[0]
    seg = x[loud[0]:loud[-1]]
    def dom(s):
        spec = np.abs(np.fft.rfft(s * np.hanning(len(s))))
        return float(np.fft.rfftfreq(len(s), 1 / SR)[np.argmax(spec[5:]) + 5])
    third = max(len(seg) // 3, 256)
    return (f"{len(x) / SR:.2f} s, peak {20 * math.log10(np.max(np.abs(x))):.1f} dBFS, "
            f"rms {20 * math.log10(np.sqrt(np.mean(x ** 2))):.1f} dBFS, "
            f"dominant {dom(seg[:third]):.0f} Hz -> {dom(seg[-third:]):.0f} Hz")


if __name__ == "__main__" or "bpy" in globals():
    os.makedirs(OUT_DIR, exist_ok=True)
    for name, fn in (("SFX_Blaster_Fire_A_WireZap", option_a), ("SFX_Blaster_Fire_B_Pew", option_b),
                     ("SFX_Blaster_Fire_C_HeavyBolt", option_c)):
        x = fn()
        print(write_wav(name, x), "|", describe(x))
    first_take = option_c()
    for number, params in C_TAKES.items():
        x = match_level(option_c(**params), first_take)
        print(write_wav("SFX_Blaster_Fire_C_HeavyBolt_" + number, x), "|", describe(x))
