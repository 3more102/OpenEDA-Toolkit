from __future__ import annotations

from pathlib import Path
import hashlib
import json
import shutil

from .environment_profile import load_environment_profile


def _sha256(path: Path) -> str:
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_name(text: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in text)


def generate_reproducibility_bundle(
    profile_or_path: dict | str | Path,
    output_dir: str | Path,
    *,
    wheel: str | Path | None = None,
    base_image: str | None = None,
) -> dict:
    """Generate a deterministic reproducibility handoff bundle.

    The bundle records the observed environment and emits a Containerfile
    skeleton.  It does not claim to reproduce unavailable EDA tools or to build
    the container image; external tool provisioning remains explicit in the
    generated lock file and comments.
    """
    profile = profile_or_path if isinstance(profile_or_path, dict) else load_environment_profile(profile_or_path)
    if profile.get("schema") != "openeda-environment-profile-v1":
        raise ValueError("unsupported environment profile schema")
    out=Path(output_dir); out.mkdir(parents=True,exist_ok=True)
    profile_path=out/"environment-profile.json"
    profile_path.write_text(json.dumps(profile,indent=2,sort_keys=True)+"\n",encoding="utf-8")

    pyver=str(profile.get("python",{}).get("version") or "3.11")
    major_minor=".".join(pyver.split(".")[:2]) if "." in pyver else "3.11"
    image=base_image or f"python:{major_minor}-slim"
    tool_rows=[]
    for row in profile.get("tools",[]):
        tool_rows.append({k:row.get(k) for k in ("name","executable","available","path","version")})
    lock={
        "schema":"openeda-toolchain-lock-v1",
        "openeda_version":profile.get("openeda_version"),
        "python_version":pyver,
        "platform":profile.get("platform",{}),
        "tools":tool_rows,
        "source_environment_profile_sha256":profile.get("profile_sha256"),
        "limitations":[
            "tool paths are evidence from the captured host and are not assumed portable",
            "unavailable external EDA tools remain unavailable until explicitly provisioned",
            "the generated Containerfile is a reproducibility skeleton and is not evidence that a container image was built",
        ],
    }
    lock_path=out/"toolchain.lock.json"
    lock_path.write_text(json.dumps(lock,indent=2,sort_keys=True)+"\n",encoding="utf-8")

    wheel_rel=None
    if wheel is not None:
        wp=Path(wheel)
        if not wp.is_file():
            raise FileNotFoundError(wp)
        wheels=out/"wheels"; wheels.mkdir(exist_ok=True)
        dest=wheels/_safe_name(wp.name); shutil.copy2(wp,dest); wheel_rel=f"wheels/{dest.name}"

    lines=[
        f"FROM {image}",
        "ENV PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1",
        "WORKDIR /work",
        "COPY environment-profile.json /opt/openeda/environment-profile.json",
        "COPY toolchain.lock.json /opt/openeda/toolchain.lock.json",
    ]
    if wheel_rel:
        lines += ["COPY wheels/ /opt/openeda/wheels/", "RUN python -m pip install --no-cache-dir /opt/openeda/wheels/*.whl"]
    else:
        lines += [f"# Supply an OpenEDA wheel matching version {profile.get('openeda_version')} before building.", "# RUN python -m pip install /opt/openeda/wheels/openeda_toolkit-*.whl"]
    available=[x for x in tool_rows if x.get("available")]
    unavailable=[x for x in tool_rows if not x.get("available")]
    lines += ["", "# External EDA tools captured from the source environment:"]
    for row in available:
        lines.append(f"# AVAILABLE {row.get('executable')}: {row.get('version') or row.get('path') or 'version unknown'}")
    for row in unavailable:
        lines.append(f"# UNAVAILABLE {row.get('executable')}: provision explicitly if required by your flow")
    lines += ["", "CMD [\"openeda\", \"doctor\"]"]
    containerfile=out/"Containerfile"
    containerfile.write_text("\n".join(lines)+"\n",encoding="utf-8")

    readme=out/"README.md"
    readme.write_text(
        "# OpenEDA reproducibility bundle\n\n"
        "This directory captures the observed Python/platform/tool environment and a Containerfile skeleton.\n"
        "It does **not** claim that unavailable EDA tools were installed or that a container image was built.\n\n"
        "Typical use:\n\n```bash\npodman build -t openeda-repro -f Containerfile .\n# or: docker build -t openeda-repro -f Containerfile .\n```\n",
        encoding="utf-8",
    )
    artifacts=[]
    for path in sorted(p for p in out.rglob("*") if p.is_file() and p.name != "bundle-manifest.json"):
        artifacts.append({"path":str(path.relative_to(out)),"size_bytes":path.stat().st_size,"sha256":_sha256(path)})
    manifest={
        "schema":"openeda-repro-bundle-v1",
        "base_image":image,
        "openeda_version":profile.get("openeda_version"),
        "wheel":wheel_rel,
        "artifacts":artifacts,
        "built_container_image":False,
    }
    manifest_path=out/"bundle-manifest.json"
    manifest_path.write_text(json.dumps(manifest,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    return {**manifest,"output_dir":str(out),"manifest":str(manifest_path)}
