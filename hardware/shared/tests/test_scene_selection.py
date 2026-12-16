"""Behaviour-driven tests for the flash side of scene selection: default_scene and Scene deploys."""

from hardware.shared.scene_selection import (
    SCENE_DEPLOY_TOKEN_KEY,
    with_scene_deploy,
)


def test_a_scene_deploy_write_sets_the_scene_and_token_and_keeps_other_boot_values():
    boot_values = {"default_scene": "tag", "brightness": 0.4}

    written = with_scene_deploy(boot_values, "red_light_green_light", "c3d4")

    assert written == {
        "default_scene": "red_light_green_light",
        SCENE_DEPLOY_TOKEN_KEY: "c3d4",
        "brightness": 0.4,
    }


def test_a_scene_deploy_write_leaves_the_given_boot_values_unchanged():
    boot_values = {"default_scene": "tag"}

    with_scene_deploy(boot_values, "red_light_green_light", "c3d4")

    assert boot_values == {"default_scene": "tag"}
