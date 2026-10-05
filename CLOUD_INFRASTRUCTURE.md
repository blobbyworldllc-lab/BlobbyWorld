# Blobby World — Cloud & Local Infrastructure Guide

## 1. Video Pipeline Strategy: Ephemeral Render-and-Wipe
The pipeline operates strictly under the **Ephemeral Zero-Permanent-Disk Pattern**:
```
[Fetch Scripts/Prompts]
       ↓
[Generate Audio (Edge-TTS) & Visuals in /tmp]
       ↓
[Assemble & Render Final MP4 with FFmpeg]
       ↓
[Upload Directly to YouTube API / Telegram Review]
       ↓
[Immediately Delete All Local Temp Files (Wipe /tmp)]
```
- **Peak Disk Footprint**: 500 MB – 1.5 GB per video.
- **End-of-Run Local Disk Left Behind**: 0 MB.

---

## 2. Dedicated Cloud VM Setup (Oracle Cloud Always Free)
To run autonomous 24/7 generation without running renders on the local machine or trading VMs:
- **Central Multi-VM Inventory**: See `Projects/system-performance/VIJAY_CLOUD_ARCHITECTURE.md`.
- **Instance Name**: `vijay-video-core`
- **Network**: `vijay-vcn` (Public Subnet) — *Never use `jith-vcn`*.
- **Shape**: `VM.Standard.A1.Flex` (Ampere ARM64)
- **Allocation**: **1 OCPU**, **6 GB RAM**, **50 GB Boot Volume**.
- **Always Free Safety**: Uses 1 OCPU / 6 GB RAM out of the tenancy's remaining 2 OCPUs / 14 GB RAM, leaving room to add +2 GB to `vijay-vcn` and keep 1 OCPU / 6 GB free for a future 4th VM.
- **SSH Key**: `C:\Users\movov\.ssh\oracle_vijay.key`

---

## 3. Remote Deployment Checklist
Once the VM IP is assigned:
1. Connect via SSH: `ssh -i C:\Users\movov\.ssh\oracle_vijay.key opc@<NEW_VM_IP>`
2. Install tools: Python 3.12, FFmpeg, git.
3. Clone repository and install dependencies (`requirements.txt`).
4. Set up daily cron / systemd timer for automated rendering.
