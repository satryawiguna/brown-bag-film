class Circle:
    def __init__(self, radius):
        self.radius = radius

    def contains(self, x, y):
        return x**2 + y**2 <= self.radius**2


class Ring:
    def __init__(self, outer_radius=18.4, inner_radius=16):
        if inner_radius >= outer_radius:
            raise ValueError("inner_radius must be smaller than outer_radius")
        self.outer = Circle(outer_radius)
        self.inner = Circle(inner_radius)

    def contains(self, x, y):
        return self.outer.contains(x, y) and not self.inner.contains(x, y)


class Canvas:
    def __init__(self, size=20, fill_char=".", background_char="#"):
        self.size = size
        self.fill_char = fill_char
        self.background_char = background_char

    def render(self, shape):
        rows = []
        for y in range(-self.size + 1, self.size + 1):
            row = ""
            for x in range(-self.size, self.size + 1):
                row += self.fill_char if shape.contains(x, y) else self.background_char
            rows.append(row)
        return "\n".join(rows)

    def draw(self, shape):
        print(self.render(shape))


if __name__ == "__main__":
    ring = Ring(18.5, 16)
    canvas = Canvas(20)
    canvas.draw(ring)