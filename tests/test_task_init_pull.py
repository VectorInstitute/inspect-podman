import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from inspect_podman import podman


def run_task_init(
    monkeypatch: pytest.MonkeyPatch, service: dict[str, Any], image_is_local: bool
) -> tuple[list[str], list[str]]:
    """Run task_init with Podman stubbed; return (images checked, services pulled)."""
    checked: list[str] = []
    pulled: list[str] = []

    async def noop(*args: Any, **kwargs: Any) -> None:
        return None

    async def create(**kwargs: Any) -> SimpleNamespace:
        return SimpleNamespace(name="task", config=None)

    async def services(project: object) -> dict[str, Any]:
        return {"default": service}

    async def image_exists(image: str) -> bool:
        checked.append(image)
        return image_is_local

    async def pull(name: str, project: object) -> Any:
        pulled.append(name)
        return type("Result", (), {"success": True, "stderr": ""})()

    monkeypatch.setattr(podman, "validate_prereqs", noop)
    monkeypatch.setattr(podman, "project_cleanup_startup", lambda: None)
    monkeypatch.setattr(podman.ComposeProject, "create", create)
    # raising=False: these helpers differ between main and #129
    for helper in ("project_record_auto_compose", "project_discard_auto_compose"):
        monkeypatch.setattr(podman, helper, lambda project: None, raising=False)
    monkeypatch.setattr(podman, "compose_build", noop)
    monkeypatch.setattr(podman, "compose_cleanup_images", noop)
    monkeypatch.setattr(podman, "compose_services", services)
    monkeypatch.setattr(podman, "podman_image_exists_locally", image_exists)
    monkeypatch.setattr(podman, "compose_pull", pull)

    asyncio.run(podman.PodmanSandboxEnvironment.task_init("task", None))
    return checked, pulled


def test_local_image_is_not_pulled(monkeypatch: pytest.MonkeyPatch) -> None:
    checked, pulled = run_task_init(
        monkeypatch, {"image": "registry.invalid/sandbox:1"}, image_is_local=True
    )
    assert checked == ["registry.invalid/sandbox:1"]
    assert pulled == []


def test_missing_image_is_pulled(monkeypatch: pytest.MonkeyPatch) -> None:
    checked, pulled = run_task_init(
        monkeypatch, {"image": "docker.io/library/ubuntu:26.04"}, image_is_local=False
    )
    assert checked == ["docker.io/library/ubuntu:26.04"]
    assert pulled == ["default"]


@pytest.mark.parametrize(
    "service",
    [
        {"image": "example/app:1", "build": "."},
        {"image": "example/app:1", "x-local": True},
    ],
)
def test_build_and_x_local_services_are_neither_checked_nor_pulled(
    monkeypatch: pytest.MonkeyPatch, service: dict[str, Any]
) -> None:
    checked, pulled = run_task_init(monkeypatch, service, image_is_local=False)
    assert checked == []
    assert pulled == []
