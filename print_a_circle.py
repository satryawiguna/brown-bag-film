def print_ring(size=20, outer=18.4, inner=16):
    for y in range(-size + 1, size + 1):
        for x in range(-size, size + 1):
            d = x**2 + y**2
            if inner**2 < d <= outer**2:
                print(".", end="")
            else:
                print("#", end="")
        print()

print_ring(20, 18.5, 16)