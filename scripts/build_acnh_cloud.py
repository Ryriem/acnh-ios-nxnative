#!/usr/bin/env python3
"""
Cloud Builder for Animal Crossing: New Horizons (01006F8002326000) iOS Host
Executes on macOS runner in GitHub Actions:
1. Extracts pre-split shader package (sh_pkg.zip)
2. Runs patch_nso.py on Update 3.0.3 modules (main, sdk, subsdk0)
3. Compiles Metal shader libraries via dmsh_build.py (IOSOUT)
4. Invokes dm/ios/tools/build_ipa.sh with DM_COPY_ROMFS=NO
Outputs lightweight AnimalCrossing_iOS_v3.0.3_host.ipa (~150MB) ready for local assembly.
"""

import os
import sys
import shutil
import zipfile
import subprocess
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / 'dm/tools'))
sys.path.insert(0, str(REPO / 'dm/gfx/tools'))
sys.path.insert(0, str(REPO / 'dm/games'))

def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

def run(cmd, env=None, cwd=None):
    log(f"Running: {' '.join(str(c) for c in cmd)}")
    res = subprocess.run(cmd, env=env, cwd=cwd)
    if res.returncode != 0:
        sys.exit(f"Command failed with exit code {res.returncode}")

def main():
    game_id = "01006F8002326000"
    work = REPO / "build_cloud"
    work.mkdir(exist_ok=True, parents=True)
    
    # 1. Unzip shader package
    sh_pkg_zip = REPO / "build_inputs/sh_pkg.zip"
    sh_pkg_dir = work / "sh_pkg"
    log(f"Unpacking {sh_pkg_zip} to {sh_pkg_dir}...")
    with zipfile.ZipFile(sh_pkg_zip) as z:
        z.extractall(sh_pkg_dir)
    
    # 2. Rewrite NSO modules
    exefs_dir = REPO / "build_inputs/exefs"
    patched_dir = work / "patched"
    patched_dir.mkdir(exist_ok=True, parents=True)
    log(f"Rewriting NSO modules from {exefs_dir} -> {patched_dir}...")
    
    for mod in ["main", "sdk", "subsdk0"]:
        mod_path = exefs_dir / mod
        if mod_path.exists():
            log(f"  -> Patching {mod}...")
            run([sys.executable, str(REPO / "dm/tools/patch_nso.py"), str(mod_path), str(patched_dir), mod],
                env=dict(os.environ, DM_GAME=game_id))
    
    # Copy metadata files
    for meta in ["main.npdm", "rtld"]:
        src = exefs_dir / meta
        if src.exists():
            shutil.copyfile(src, patched_dir / meta)

    # 3. Compile Metal Shaders
    msl_ios = work / "ios/dmsh_b"
    msl_ios.mkdir(exist_ok=True, parents=True)
    log("Compiling iOS Metal Shaders via dmsh_build.py...")
    import dmsh_chain
    chain_v = dmsh_chain.version()
    log(f"DMSH Chain Version: {chain_v}")
    
    build_env = dict(os.environ,
                     DM_GAME=game_id,
                     IOSOUT=str(msl_ios),
                     DMSH_TARGETS="ios")
    
    run([sys.executable, str(REPO / "dm/gfx/tools/dmsh_build.py"), str(sh_pkg_dir), str(work / "sh_cache")],
        env=build_env)

    # 4. Configure iCloud Save Sync in launcher & project
    log("Configuring iCloud Save Sync default...")
    front_ios_m = REPO / "dm/ios/Sources/front_ios.m"
    if front_ios_m.exists():
        content = front_ios_m.read_text(encoding="utf-8")
        if 'DM_SAVE_SYNC' not in content:
            content = content.replace('dm_cloud_saves_env();', 'setenv("DM_SAVE_SYNC", "icloud", 0);\ndm_cloud_saves_env();')
            front_ios_m.write_text(content, encoding="utf-8")

    project_yml = REPO / "dm/ios/project.yml"
    if project_yml.exists():
        proj_text = project_yml.read_text(encoding="utf-8")
        proj_text = proj_text.replace("UIFileSharingEnabled: false", "UIFileSharingEnabled: true")
        project_yml.write_text(proj_text, encoding="utf-8")

    # 5. Build DmIOS.app Host IPA
    out_ipa = REPO / "AnimalCrossing_iOS_v3.0.3_host.ipa"
    log(f"Building host IPA -> {out_ipa}...")
    
    # Fake control.nacp & icon if needed
    data_pkg = work / "data" / "v3.0.3"
    data_pkg.mkdir(exist_ok=True, parents=True)
    if (REPO / "build_inputs/control.nacp").exists():
        shutil.copyfile(REPO / "build_inputs/control.nacp", data_pkg / "control.nacp")
    if (REPO / "build_inputs/icon.jpg").exists():
        shutil.copyfile(REPO / "build_inputs/icon.jpg", data_pkg / "icon.jpg")

    ipa_env = dict(os.environ,
                   GAME=game_id,
                   W=str(work),
                   PATCHED=str(patched_dir),
                   MSL_IOS=str(msl_ios),
                   CONTROL=str(data_pkg / "control.nacp"),
                   DM_COPY_ROMFS="NO",
                   DM_SAVE_SYNC="icloud")
    
    run(["bash", str(REPO / "dm/ios/tools/build_ipa.sh"), str(out_ipa)],
        env=ipa_env,
        cwd=REPO / "dm/ios")
    
    log(f"BUILD SUCCESS! Output artifact: {out_ipa} ({out_ipa.stat().st_size / (1024*1024):.2f} MB)")

if __name__ == "__main__":
    main()
