"""Derives an accurate, manifest-based installation guide from actual project files."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

from ..models import Project
from ..scaffolder import resolve_project_dir, slugify


def _parse_env_example(env_path: Path) -> Dict[str, List[str]]:
    required: List[str] = []
    optional: List[str] = []
    if not env_path.is_file():
        return {"required": required, "optional": optional}
    for raw in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if not key:
            continue
        if not val or "your_" in val.lower() or "changeme" in val.lower():
            required.append(key)
        else:
            optional.append(f"{key} (default: {val})")
    return {"required": required, "optional": optional}


def build_installation_guide(project: Project, version: str = "v1.0.0") -> Dict[str, Any]:
    """Inspects the actual project directory and derives a 7-step installation guide."""
    project_dir = resolve_project_dir(project)
    slug = slugify(project.name)
    zip_name = (
        project.package_metadata.package_filename
        if project.package_metadata
        else f"{slug}-{project.id[:8]}-{version}.zip"
    )

    has_python_req = (project_dir / "requirements.txt").is_file() or (project_dir / "backend" / "requirements.txt").is_file()
    has_pyproject = (project_dir / "pyproject.toml").is_file()
    has_uv_lock = (project_dir / "uv.lock").is_file()
    pkg_json_path = (
        project_dir / "frontend" / "package.json"
        if (project_dir / "frontend" / "package.json").is_file()
        else (project_dir / "package.json" if (project_dir / "package.json").is_file() else None)
    )
    has_node = pkg_json_path is not None
    has_docker = (project_dir / "docker-compose.yml").is_file() or (project_dir / "Dockerfile").is_file()

    prerequisites: List[Dict[str, str]] = []
    if has_python_req or has_pyproject:
        prerequisites.append({"tool": "Python", "recommended": "3.11+", "reason": "Detected Python manifest"})
    if has_uv_lock:
        prerequisites.append({"tool": "uv", "recommended": "latest", "reason": "Detected uv.lock"})
    if has_node:
        prerequisites.append({"tool": "Node.js & npm", "recommended": "20 LTS+", "reason": f"Detected {pkg_json_path.relative_to(project_dir).as_posix()}"})
    if has_docker:
        prerequisites.append({"tool": "Docker", "recommended": "24+", "reason": "Detected container configuration"})

    install_commands: List[str] = []
    if (project_dir / "backend" / "requirements.txt").is_file():
        install_commands.append("python -m venv .venv")
        install_commands.append(".venv/Scripts/activate  # or source .venv/bin/activate on Linux/macOS")
        install_commands.append("pip install -r backend/requirements.txt")
    elif (project_dir / "requirements.txt").is_file():
        install_commands.append("python -m venv .venv")
        install_commands.append("pip install -r requirements.txt")
    elif has_uv_lock:
        install_commands.append("uv sync")

    if pkg_json_path is not None:
        rel_dir = pkg_json_path.parent.relative_to(project_dir).as_posix()
        prefix = f"cd {rel_dir} && " if rel_dir != "." else ""
        has_lock = (pkg_json_path.parent / "package-lock.json").is_file()
        install_commands.append(f"{prefix}{'npm ci' if has_lock else 'npm install'}")

    env_path = (
        project_dir / ".env.example"
        if (project_dir / ".env.example").is_file()
        else project_dir / "backend" / ".env.example"
    )
    env_vars = _parse_env_example(env_path)

    run_commands: List[str] = []
    if (project_dir / "backend" / "app" / "main.py").is_file():
        run_commands.append("uvicorn backend.app.main:app --host 127.0.0.1 --port 8000")
    elif (project_dir / "main.py").is_file():
        run_commands.append("python main.py")
    if pkg_json_path is not None:
        try:
            pkg_data = json.loads(pkg_json_path.read_text(encoding="utf-8"))
            scripts = pkg_data.get("scripts", {})
            rel_dir = pkg_json_path.parent.relative_to(project_dir).as_posix()
            prefix = f"cd {rel_dir} && " if rel_dir != "." else ""
            if "dev" in scripts:
                run_commands.append(f"{prefix}npm run dev")
            elif "start" in scripts:
                run_commands.append(f"{prefix}npm start")
        except Exception:
            pass
    if has_docker and not run_commands:
        run_commands.append("docker compose up --build")

    verify_commands: List[str] = []
    if (project_dir / "backend" / "tests").is_dir() or list(project_dir.glob("test_*.py")):
        verify_commands.append("pytest -v")
    if (project_dir / "backend" / "app" / "main.py").is_file():
        verify_commands.append("curl http://127.0.0.1:8000/health")

    return {
        "project_id": project.id,
        "project_name": project.name,
        "version": version,
        "steps": [
            {
                "step": 1,
                "title": "Download Archive",
                "instructions": f"Download {zip_name} from the Project Delivery panel.",
            },
            {
                "step": 2,
                "title": "Extract Archive",
                "os_commands": {
                    "windows": f"Expand-Archive -Path {zip_name} -DestinationPath .\\{slug}",
                    "linux": f"unzip {zip_name} -d ./{slug}",
                    "macos": f"unzip {zip_name} -d ./{slug}",
                },
            },
            {
                "step": 3,
                "title": "Verify Prerequisites",
                "prerequisites": prerequisites,
            },
            {
                "step": 4,
                "title": "Install Dependencies",
                "commands": install_commands or ["No external dependency manifests detected."],
            },
            {
                "step": 5,
                "title": "Configure Environment",
                "env_template": env_path.relative_to(project_dir).as_posix() if env_path.is_file() else None,
                "required_variables": env_vars["required"],
                "optional_variables": env_vars["optional"],
                "instructions": "Copy the .env.example template to .env and fill in required values locally. Never commit .env or paste secrets into diagnostics.",
            },
            {
                "step": 6,
                "title": "Run Application",
                "commands": run_commands or ["Review README.md for project-specific entrypoints."],
            },
            {
                "step": 7,
                "title": "Verify Installation",
                "commands": verify_commands or ["Confirm application starts without errors."],
            },
        ],
    }
