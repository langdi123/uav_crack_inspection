#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CRACKMAMBA_DIR="${PROJECT_ROOT}/third_party/CrackMamba"
CRACKMAMBA_REPO="https://github.com/shengyu27/CrackMamba.git"

echo "[1/5] Project: ${PROJECT_ROOT}"
mkdir -p "${PROJECT_ROOT}/third_party"

echo "[2/5] Checking PyTorch CUDA environment"
python - <<'PY'
import torch

print("torch:", torch.__version__)
print("cuda:", torch.cuda.is_available())
print("cuda version:", torch.version.cuda)
if not torch.cuda.is_available():
    raise SystemExit("CUDA is not available. Activate the GPU training environment first.")

x = torch.randn(256, 256, device="cuda")
y = x @ x
torch.cuda.synchronize()
print("gpu smoke test ok:", tuple(y.shape))
PY

echo "[3/5] Fetching CrackMamba source"
if [ -d "${CRACKMAMBA_DIR}/.git" ]; then
  git -C "${CRACKMAMBA_DIR}" pull --ff-only
else
  rm -rf "${CRACKMAMBA_DIR}"
  git clone "${CRACKMAMBA_REPO}" "${CRACKMAMBA_DIR}"
fi

echo "[4/5] Installing CrackMamba without downgrading torch"
python -m pip install -e "${CRACKMAMBA_DIR}"
python -m pip install timm torchinfo einops numba yacs monai==1.3.0
python "${PROJECT_ROOT}/scripts/patch_crackmamba_local.py"

echo "[5/5] Verifying CrackMamba import"
python - <<'PY'
import torch
from nnunetv2.nets.CrackMamba import CrackMamba

print("torch:", torch.__version__)
print("cuda:", torch.cuda.is_available())
print("CrackMamba import ok")
PY

echo "CrackMamba setup finished."
