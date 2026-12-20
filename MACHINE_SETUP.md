# Machine Setup Guide

This guide provides a generic, reproducible setup for running **Radiator Tube Analysis** on **Windows with WSL2**, **Python + CadQuery**, and **OpenFOAM**.

> **Security Note:** Never store passwords, personal access tokens, SSH private keys, or login details in this repository. Use SSH keys stored outside the repo (`~/.ssh/`) or your OS credential manager for GitHub authentication.

---

## 1. Prerequisites (Windows Host)

- **Windows 10/11 (64-bit)** with virtualization enabled in BIOS.
- **Git for Windows** (optional if you only use Git inside WSL, recommended if editing/committing from Windows as well).
- **WSL2** with an Ubuntu LTS distribution (e.g., Ubuntu 22.04 or 24.04).
- **ParaView** (Windows desktop app recommended for fast GPU-accelerated visualization of OpenFOAM cases).

### Verify / Install WSL2

Run in an elevated PowerShell window:

```powershell
wsl --status
wsl --list --verbose
```

If Ubuntu is not installed yet:

```powershell
wsl --install -d Ubuntu-24.04
```

Restart if prompted, then launch Ubuntu and create your local Linux user account.

---

## 2. Git & Repository Setup

Configure your identity locally (never committed to the repo):

```bash
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

Authentication options (pick one):
- **SSH key** (recommended): generate with `ssh-keygen -t ed25519 -C "you@example.com"` and add the public key to GitHub.
- **GitHub CLI (`gh`)** or **Git Credential Manager**: handles HTTPS tokens securely outside the repo.

Clone the repository (from Windows or inside WSL):

```bash
git clone <repository-url>
cd Radiator_Tube_Analysis
```

> **WSL Performance Tip:** Heavy OpenFOAM I/O runs noticeably faster inside the Linux filesystem (e.g., `~/work/`). A practical pattern is keeping the repo on Windows (or WSL) and staging active OpenFOAM run directories inside WSL, avoiding large generated mesh files in Git.

---

## 3. Python Environment (CadQuery & Automation)

CadQuery depends on OpenCASCADE (`OCP`), which can lag behind the very newest Python releases. **Python 3.11 or 3.12** is recommended for smooth CadQuery installation.

### Option A: Conda / Miniforge (Recommended for CadQuery)

```bash
conda create -n radiator-cfd python=3.11 -c conda-forge
conda activate radiator-cfd
conda install -c conda-forge cadquery numpy pandas matplotlib scipy
```

### Option B: `venv` + `pip`

```bash
python3.11 -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux / WSL:        source .venv/bin/activate
pip install --upgrade pip
pip install cadquery numpy pandas matplotlib scipy
```

### Quick Verification

```bash
python -c "import cadquery as cq; print('CadQuery:', cq.__version__)"
```

---

## 4. OpenFOAM Setup (Inside WSL Ubuntu)

This project targets **OpenFOAM Foundation 14** (`openfoam14`). Keep all contributors on the same release so solver names and dictionary syntax match.

### Example: OpenFOAM Foundation 14 (via apt)

```bash
sudo sh -c "wget -O - https://dl.openfoam.org/gpg.key > /etc/apt/trusted.gpg.d/openfoam.asc"
sudo add-apt-repository http://dl.openfoam.org/ubuntu
sudo apt-get update
sudo apt-get install -y openfoam14
```

### Source OpenFOAM Environment

Add this line to your `~/.bashrc` inside WSL:

```bash
source /opt/openfoam14/etc/bashrc
```

### Verify OpenFOAM & Meshing Tools

```bash
blockMesh -help
snappyHexMesh -help
checkMesh -help
foamVersion || echo "$WM_PROJECT_VERSION"
```

---

## 5. Additional Helpful Tools (WSL)

```bash
sudo apt-get update
sudo apt-get install -y \
  build-essential \
  python3 python3-pip python3-venv \
  git curl wget unzip
```

Optional meshing / post-processing utilities:
- **cfMesh** (if we choose to benchmark alternatives to `snappyHexMesh`).
- **Gmsh** (optional alternative mesher).
- **ParaView** on Windows: open OpenFOAM cases by creating an empty `case.foam` file inside the case directory (`touch case.foam`) and opening it in ParaView.

---

## 6. Verified Machine State & Checklist

Status from the latest environment check (no usernames or credentials stored):

- [x] **WSL2** installed and running (`Ubuntu-26.04`, Ubuntu 26.04.1 LTS / `resolute`, Version 2)
- [x] **Git** installed in WSL (`git 2.53.0`) — *note: not on default Windows `PATH`*
- [x] **Python** present in WSL (`3.14.4`) and Windows (`3.14`)
- [x] **CadQuery** installed and verified in WSL venv (`~/radiator-venv`) — *Note: Windows Application Control / Smart App Control blocked `OCP.pyd` on the Windows host, so running CadQuery inside WSL keeps CAD + OpenFOAM in one place*
- [x] **OpenFOAM 14** (`openfoam14`) installed in WSL (`/opt/openfoam14`, sourced in `~/.bashrc`)
- [x] `blockMesh`, `snappyHexMesh`, `checkMesh`, and `foamRun` verified in WSL
- [ ] **ParaView** installed for inspecting meshes and flow fields

### Finish OpenFOAM 14 Install (Run Interactively in WSL)

Because `sudo` requires an interactive password, run these commands in your Ubuntu WSL terminal:

```bash
sudo sh -c "wget -O - https://dl.openfoam.org/gpg.key > /etc/apt/trusted.gpg.d/openfoam.asc"
sudo add-apt-repository http://dl.openfoam.org/ubuntu
sudo apt-get update
sudo apt-get install -y openfoam14
echo "source /opt/openfoam14/etc/bashrc" >> ~/.bashrc
source /opt/openfoam14/etc/bashrc
```

Verify the install:

```bash
which blockMesh snappyHexMesh checkMesh foamRun
```

> **Note for AI Agents:** Do not attempt to run `sudo` non-interactively or store passwords. On Windows, invoke WSL commands with `wsl -d Ubuntu-26.04 -e bash -lc "..."` and verify OpenFOAM tools by sourcing `/opt/openfoam14/etc/bashrc` first.
