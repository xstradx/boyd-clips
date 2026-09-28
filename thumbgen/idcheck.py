"""Identity check: are the faces in a generated thumbnail the same people as the source?

ArcFace (insightface buffalo_l w600k_r50, ONNX) embeddings, YuNet detection + 5-point
alignment. Prints cosine similarity of every face in the candidate against each
reference. No thresholds are law: the script also prints a same-footage baseline
(two different source frames of the same person) and a cross-person negative so the
numbers can be read in context.

Usage:
  python thumbgen/idcheck.py CANDIDATE.png --ref defendant=REF.png --ref judge=REF2.png
"""
import argparse, os, sys
import numpy as np, cv2, onnxruntime as ort

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YUNET = os.path.join(ROOT, "models", "yunet2023.onnx")
if not os.path.exists(YUNET):
    YUNET = os.path.join(ROOT, ".claude", "worktrees", "boyd-timeline-captions", "models", "yunet2023.onnx")
ARCFACE = "D:/AI-Models/insightface/w600k_r50.onnx"

# standard ArcFace 112x112 template (insightface arcface_dst)
DST = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366],
                [41.5493, 92.3655], [70.7299, 92.2041]], dtype=np.float32)

_sess = None
def sess():
    global _sess
    if _sess is None:
        prov = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        _sess = ort.InferenceSession(ARCFACE, providers=prov)
    return _sess

def detect(img, min_size=24):
    h, w = img.shape[:2]
    det = cv2.FaceDetectorYN.create(YUNET, "", (w, h), 0.6, 0.3, 5000)
    det.setInputSize((w, h))
    _, faces = det.detect(img)
    out = []
    if faces is None:
        return out
    for f in faces:
        x, y, bw, bh = f[:4]
        if bh < min_size:
            continue
        lm = f[4:14].reshape(5, 2).astype(np.float32)  # re, le, nose, rm, lm
        out.append({"box": (int(x), int(y), int(bw), int(bh)), "lm": lm, "score": float(f[14])})
    out.sort(key=lambda d: -d["box"][3])
    return out

def embed(img, lm):
    M, _ = cv2.estimateAffinePartial2D(lm, DST, method=cv2.LMEDS)
    crop = cv2.warpAffine(img, M, (112, 112), borderValue=0)
    blob = cv2.dnn.blobFromImage(crop, 1.0 / 127.5, (112, 112), (127.5, 127.5, 127.5), swapRB=True)
    e = sess().run(None, {sess().get_inputs()[0].name: blob})[0][0]
    return e / np.linalg.norm(e)

def faces_with_embeddings(path, upscale_small=True):
    img = cv2.imread(path, cv2.IMREAD_COLOR)
    if img is None:
        sys.exit(f"cannot read {path}")
    # tiny sources (raw 180px crops): upscale so YuNet fires
    if upscale_small and max(img.shape[:2]) < 400:
        s = 640 / max(img.shape[:2])
        img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
    fs = detect(img)
    for f in fs:
        f["emb"] = embed(img, f["lm"])
    return img, fs

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("candidate")
    ap.add_argument("--ref", action="append", default=[], help="name=path (largest face in path is the reference)")
    ap.add_argument("--baseline", action="append", default=[], help="name=path second source frame of same person, for context")
    a = ap.parse_args()

    refs = {}
    for r in a.ref:
        name, p = r.split("=", 1)
        _, fs = faces_with_embeddings(p)
        if not fs:
            print(f"[ref {name}] NO FACE in {p}"); continue
        refs[name] = fs[0]["emb"]
    for b in a.baseline:
        name, p = b.split("=", 1)
        _, fs = faces_with_embeddings(p)
        if fs and name in refs:
            print(f"baseline {name}: same person, different source frame -> {float(refs[name] @ fs[0]['emb']):.3f}")
    names = list(refs)
    if len(names) >= 2:
        print(f"negative  {names[0]} vs {names[1]} -> {float(refs[names[0]] @ refs[names[1]]):.3f}")

    img, fs = faces_with_embeddings(a.candidate, upscale_small=False)
    H, W = img.shape[:2]
    print(f"candidate {os.path.basename(a.candidate)} {W}x{H}: {len(fs)} face(s)")
    for i, f in enumerate(fs):
        x, y, w, h = f["box"]
        sims = {n: float(refs[n] @ f["emb"]) for n in refs}
        best = max(sims, key=sims.get) if sims else "-"
        side = "L" if x + w / 2 < W / 2 else "R"
        print(f"  face{i} {side} box=({x},{y},{w},{h}) h={h/H:.2f}H  " +
              "  ".join(f"{n}={v:.3f}" for n, v in sims.items()) + f"  -> {best}")

if __name__ == "__main__":
    main()
