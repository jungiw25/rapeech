"""라피치 브랜드 반복 영상(당근 팀 문화 배너 오마주): 장면 5개를 카메라를 휙 돌리는 전환으로 잇고, 끝이 처음으로 이어지게 만든다.
장면 클립은 힉스필드(Kling 4.0, 첫 프레임은 GPT Image 2.6)로 만든 clips/s1~s5.mp4.
사용법: python3 video/brand-loop/assemble.py  → out/rapeech_loop_16x9.mp4 (소리 없음, 자동 재생·반복용)
"""
import subprocess
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
W, H, FPS = 1920, 1080, 24
# (클립, 시작 초, 길이 초): 각 5초 클립에서 움직임이 좋은 구간만 쓴다
# s3: 자물쇠가 열려 있다가 3.8초에 잠김 / s4: 2.5초 뒤 천장 구멍이 늘어나는 오류 → 앞부분만
# s5: 2.4초 뒤 유리 빌딩이 보라 덩어리로 바뀌는 오류 → 앞 2.4초를 0.6배속으로 늘린 s5slow(ffmpeg minterpolate)
CUTS = [("s1", 2.6, 1.8), ("s2", 0.8, 2.2), ("s3", 3.0, 1.95), ("s4", 0.3, 2.1), ("s5slow", 0.0, 4.0)]
K = 5                      # 전환 한쪽에 쓰는 프레임 수(5+5 = 약 0.42초)
DIRS = [1, -1, 1, -1, 1]   # 전환마다 휙 도는 방향(오른쪽→왼쪽, 왼쪽→오른쪽 번갈아)


def frames(name, ss, dur):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(ss), "-t", str(dur), "-i", str(HERE / "clips" / f"{name}.mp4"),
                          "-vf", f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return list(np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3))


def hblur(a, r):
    """가로 방향으로만 흐림(카메라가 빠르게 돌 때의 번짐)."""
    if r < 1:
        return a
    r = int(r)
    p = np.pad(a.astype(np.float32), ((0, 0), (r, r), (0, 0)), mode="edge")
    c = np.cumsum(p, axis=1)
    return ((c[:, 2 * r:] - np.concatenate([np.zeros_like(c[:, :1]), c[:, :-2 * r - 1]], axis=1)) / (2 * r + 1)).astype(np.uint8)


def shift(a, dx):
    dx = int(dx)
    return np.roll(a, -dx, axis=1) if dx else a


def whip(a_tail, b_head, d):
    """앞 장면이 한쪽으로 휙 빠지고 다음 장면이 같은 방향에서 휙 들어옴. 가운데에서 짧게 섞는다."""
    out, n = [], len(a_tail) + len(b_head)
    for i, f in enumerate(a_tail + b_head):
        t = (i + 0.5) / n                         # 0~1
        e = np.sin(np.pi * t)                      # 가운데가 가장 빠름
        r = 6 + 150 * e
        if i < len(a_tail):
            g = hblur(shift(f, d * 520 * t * t), r)
        else:
            u = 1 - t
            g = hblur(shift(f, -d * 520 * u * u), r)
        out.append(g)
    m = len(a_tail)                                # 경계 두 프레임을 섞어 끊김을 줄임
    mix = ((out[m - 1].astype(np.float32) + out[m].astype(np.float32)) / 2).astype(np.uint8)
    out[m - 1], out[m] = mix, mix
    return out


def grade(f, i, vig, grain):
    x = f.astype(np.float32) / 255
    x = np.clip((x - 0.5) * 1.06 + 0.5 + 0.005, 0, 1)                # 대비 약간
    x = x * vig[..., None] + grain[i % len(grain)][..., None]         # 가장자리 살짝 어둡게 + 필름 입자
    return (np.clip(x, 0, 1) * 255).astype(np.uint8)


def main():
    segs = [frames(*c) for c in CUTS]
    body = []
    for k, s in enumerate(segs):
        body.append(s)
    seq = []
    n = len(segs)
    # 순환: 마지막 장면 → 첫 장면 전환의 뒤쪽 절반으로 시작하고, 앞쪽 절반으로 끝나 끊김 없이 반복된다
    trans = [whip(segs[k][-K:], segs[(k + 1) % n][:K], DIRS[k]) for k in range(n)]
    seq += trans[n - 1][K:]
    for k in range(n):
        core = segs[k][K: len(segs[k]) - K]
        seq += core
        seq += trans[k][:K] if k == n - 1 else trans[k]
    yy, xx = np.mgrid[0:H, 0:W]
    v = ((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2
    vig = 1 - 0.14 * np.clip(v - 0.45, 0, 1)
    rng = np.random.default_rng(5)
    grain = [rng.normal(0, 0.009, (H, W)).astype(np.float32) for _ in range(6)]
    out = HERE / "out" / "rapeech_loop_16x9.mp4"
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "libx264", "-profile:v", "high", "-crf", "23", "-preset", "slow", "-tune", "film", "-maxrate", "9M", "-bufsize", "18M", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(out)],
                         stdin=subprocess.PIPE)
    for i, f in enumerate(seq):
        p.stdin.write(grade(f, i, vig, grain).tobytes())
    p.stdin.close(); p.wait()
    print(out, f"{len(seq) / FPS:.2f}s")


if __name__ == "__main__":
    main()
