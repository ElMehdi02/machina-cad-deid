from studio_mesh import make_step_figure


MESH = {
    "vertices": [
        [0, 0, 0],
        [100, 0, 0],
        [0, 50, 0],
        [0, 0, 20],
    ],
    "triangles": [
        [0, 2, 1],
        [0, 1, 3],
        [0, 3, 2],
        [1, 2, 3],
    ],
}


def test_default_model_color():
    figure = make_step_figure(MESH)
    assert figure.data[0].color == "#2dd4bf"


def test_original_model_color():
    figure = make_step_figure(MESH, color="#94a9c2")
    assert figure.data[0].color == "#94a9c2"


def test_comparison_height():
    figure = make_step_figure(MESH, height=420)
    assert figure.layout.height == 420


def test_camera_projection():
    figure = make_step_figure(MESH)
    assert figure.layout.scene.camera.projection.type == "perspective"


def test_camera_position():
    figure = make_step_figure(MESH)
    eye = figure.layout.scene.camera.eye
    assert (eye.x, eye.y, eye.z) == (2.8, 2.8, 2.1)


def test_proportional_geometry():
    figure = make_step_figure(MESH)
    assert figure.layout.scene.aspectmode == "data"
    assert list(figure.data[0].x) == [0, 100, 0, 0]
    assert list(figure.data[0].y) == [0, 0, 50, 0]
    assert list(figure.data[0].z) == [0, 0, 0, 20]
