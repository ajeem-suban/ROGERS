"""Vercel deployment provider (stub implementation).
This provider demonstrates the expected interface without requiring actual network calls.
It builds a Vercel deployment by invoking the `vercel` CLI if available; if the CLI is missing
or the VERCEL_TOKEN env var is not set, it returns a simulated successful run.
"""

from .provider_base import DeploymentProvider
from typing import Dict, Any
import os, subprocess, uuid, shutil
from pathlib import Path

class VercelProvider(DeploymentProvider):
    def detect_stack(self, project_path: str) -> Dict[str, Any]:
        # Very simple detection: presence of a package.json with a "vercel-build" script
        pkg_json = Path(project_path) / "package.json"
        has_pkg = pkg_json.is_file()
        has_vercel_script = False
        if has_pkg:
            try:
                import json
                data = json.loads(pkg_json.read_text())
                scripts = data.get("scripts", {})
                has_vercel_script = "vercel-build" in scripts
            except Exception:
                pass
        return {"has_vercel": has_pkg and has_vercel_script}

    def validate_readiness(self, project_path: str) -> Dict[str, Any]:
        # Re‑use the generic verifier for build & tests – same as Docker
        from ..deployment.verifier import DeploymentVerifier
        from ..models import Project
        fake_proj = Project(id="tmp", name="tmp", blueprint=None, package_metadata=None)  # type: ignore
        report = DeploymentVerifier.evaluate(fake_proj, Path(project_path))
        return {
            "overall_status": report.overall_status,
            "can_deploy": report.can_deploy,
            "score": report.score,
            "details": [c.dict() for c in report.checks],
        }

    def generate_plan(self, project_path: str, platform: str) -> Dict[str, Any]:
        # Vercel plan consists of the project path and a random deployment id
        deployment_id = uuid.uuid4().hex[:12]
        return {
            "platform": "vercel",
            "project_path": project_path,
            "deployment_id": deployment_id,
        }

    def execute(self, plan: Dict[str, Any]) -> str:
        run_id = uuid.uuid4().hex
        project_path = plan["project_path"]
        # If the Vercel CLI is available, we invoke it; otherwise we simulate.
        vercel_cli = shutil.which("vercel")
        token = os.getenv("VERCEL_TOKEN")
        if vercel_cli and token:
            # "vercel --prod" will deploy the current directory.
            cmd = [vercel_cli, "--prod", "--token", token]
            subprocess.Popen(
                cmd,
                cwd=project_path,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                shell=False,
            )
        else:
            # Simulated short‑sleep to mimic a successful deployment.
            import threading, time
            def _dummy():
                time.sleep(2)
            threading.Thread(target=_dummy, daemon=True).start()
        return run_id

    def rollback(self, run_id: str) -> bool:
        # Vercel rollback is not trivially supported via CLI – we mark as not implemented.
        return False
