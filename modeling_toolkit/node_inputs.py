"""Read and write Geometry Nodes modifier inputs across Blender RNA versions."""


def get_input(modifier, socket):
    if hasattr(modifier, "properties"):
        return getattr(modifier.properties.inputs, socket.identifier).value
    return modifier.get(socket.identifier, socket.default_value)


def set_input(modifier, socket, value):
    if hasattr(modifier, "properties"):
        getattr(modifier.properties.inputs, socket.identifier).value = value
    else:
        modifier[socket.identifier] = value
