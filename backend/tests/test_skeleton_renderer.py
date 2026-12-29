"""Synthetic body points for renderer tests only."""
from types import SimpleNamespace

import numpy as np
import pytest

from app.computer_vision import skeleton_renderer as renderer


def point(x, y=0.5, visibility=1, presence=None, key=11):
    return SimpleNamespace(landmark_id=key, x=x, y=y, visibility=visibility, presence=presence)


def test_body_topology_and_colours():
    assert set(renderer.CONNECTIONS) == {
        (11, 12), (11, 13), (13, 15), (12, 14), (14, 16),
        (15, 17), (15, 19), (15, 21), (17, 19),
        (16, 18), (16, 20), (16, 22), (18, 20),
        (11, 23), (12, 24), (23, 24), (23, 25), (25, 27), (24, 26), (26, 28),
        (27, 29), (29, 31), (27, 31), (28, 30), (30, 32), (28, 32),
    }
    assert renderer.GREEN == (0x5E, 0xC5, 0x22)
    assert renderer.OUTLINE == (0x3D, 0x80, 0x15)
    assert renderer.CONTRAST == (17, 17, 17)
    assert renderer.WHITE == (255, 255, 255)


@pytest.mark.parametrize("width,height", [(721, 1281), (1281, 721)])
def test_render(width, height):
    original = np.zeros((height, width, 3), np.uint8)
    points = {11: (0.25, 0.5), 12: (0.75, 0.5)}
    image = renderer.render_skeleton(original, points)
    assert image.shape == original.shape
    assert not original.any()
    assert tuple(image[height // 2, width // 2]) == renderer.GREEN
    assert tuple(image[height // 2, width // 4]) == renderer.WHITE
    assert renderer.pixel_position(1, 0, width, height) == (width - 1, 0)
    assert renderer.pixel_position(0.25, 0.5, width, height) == (width // 4, height // 2)


def test_scale():
    def area(size):
        frame = np.zeros((size, size, 3), np.uint8)
        return np.count_nonzero(renderer.render_skeleton(frame, {11: (0.5, 0.5)}))
    assert area(1080) > area(360)


@pytest.mark.parametrize("bad", [
    point(-0.2), point(1.1), point(0.5, -1), point(float("nan")), point(0.5, float("inf")),
    point(0.5, visibility=None), point(0.5, visibility=0.49), point(0.5, presence=0.4),
    point(0.5, key=0),
])
def test_reject_unreliable(bad):
    assert renderer.reliable_points([bad], 0.5) == {}


def test_missing_endpoint():
    points = renderer.reliable_points([point(0.1, visibility=0.5), point(0.9, key=12, visibility=0)], 0.5)
    assert points == {11: (0.1, 0.5)}
    original = np.zeros((200, 200, 3), np.uint8)
    result = renderer.render_skeleton(original, points)
    assert not result[:, 50:].any()
    assert np.array_equal(renderer.render_skeleton(original, {}), original)


def test_matching():
    frames = [SimpleNamespace(landmarks=[point(x)]) for x in [0.2, 0.6, 1]]
    pose = SimpleNamespace(frames=frames, frame_step=1, fps=30)
    assert renderer.match_frame(pose, 1, 0.5, True) == ({11: (0.6, 0.5)}, "detected")
    pose.frame_step = 2
    points, kind = renderer.match_frame(pose, 1, 0.5, True)
    assert points[11] == pytest.approx((0.4, 0.5))
    assert kind == "interpolated"
    assert renderer.match_frame(pose, 1, 0.5, False) == ({}, "none")
    for index in (-1, 5, 6):
        assert renderer.match_frame(pose, index, 0.5, True) == ({}, "none")
    pose.frame_step = 7
    assert renderer.match_frame(pose, 1, 0.5, True) == ({}, "none")
    pose.frame_step = 2
    for missing in ([], [point(0.6, visibility=0.2)]):
        frames[1].landmarks = missing
        for index in (1, 2, 3):
            assert renderer.match_frame(pose, index, 0.5, True) == ({}, "none")
