"""Package helm/oan-pula-integration with this build's image and publish it to oan-helm's chart channels.

Run by the Jenkins stage "Chart" of every develop and staging build. The steps are oan-helm's scripts/ci/app_chart.py,
as in the other application repositories; this file only holds the constants of this repository and loads that file
at OAN_HELM_REF:

    package_chart.py version   the chart version, also the image tag: <pyproject.toml version>-<develop|staging>.<BUILD_NUMBER>
    package_chart.py package   writes built-chart/oan-pula-integration-<version>.tgz with the image pinned by digest
    package_chart.py publish   adds built-chart/ to oan-helm repository/develop/ (develop) or repository/staging/
                               (staging: Rancher's oan-staging, from which UAT installs)

staging builds and deploys its own image (Jenkinsfile), so it packages that image too: the staging chart is exactly
what staging (QA) runs, not a promotion of the develop chart.

See the docstring of app_chart.py for the environment each action needs.
"""

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OAN_HELM = "https://github.com/Centre-for-Open-Societal-Systems/oan-helm.git"
# The publishing scripts (scripts/ci) of oan-helm: pinned, moved on purpose.
OAN_HELM_REF = "9e8968bbf34a8efe41a45d98b91f92d9e69f403e"

ENVIRONMENT = "staging" if os.environ.get("BRANCH_NAME") == "staging" else "dev"

CONFIG = {
    "chart": "oan-pula-integration",
    "source_repository": "Centre-for-Open-Societal-Systems/oan-pula-integration",
    "release_name": "oan-pula-integration",
    "release_namespace": "farmer-services",
    "values_overlay": "helm/environments/%s.yaml" % ENVIRONMENT,
    "image_path": "image",
    "version": {"file": "pyproject.toml", "pattern": r'(?m)^version = "(\d+\.\d+\.\d+)"$'},
}


def load_app_chart(work):
    """scripts/ci of oan-helm at OAN_HELM_REF, without its repository/ archives."""
    target = work / "oan-helm"
    for command in (
        ["git", "clone", "--quiet", "--filter=blob:none", "--sparse", "--no-checkout", OAN_HELM, str(target)],
        ["git", "sparse-checkout", "set", "scripts/ci"],
        ["git", "checkout", "--quiet", OAN_HELM_REF],
    ):
        subprocess.run(command, cwd=str(target if command[1] != "clone" else ROOT), check=True)
    spec = importlib.util.spec_from_file_location("oan_app_chart", str(target / "scripts/ci/app_chart.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    work = Path(tempfile.mkdtemp(prefix="oan-helm-"))
    try:
        sys.exit(load_app_chart(work).main(CONFIG, ROOT))
    finally:
        shutil.rmtree(str(work), ignore_errors=True)
