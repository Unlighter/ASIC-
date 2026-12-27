"""Print a full-store diagnostic for loader.qualify."""


def program():
    return "".join(f"li r0 {i}\nxori r0 165\npublish r0\nhalt\n" for i in range(256))


if __name__ == "__main__":
    print(program(),end="")
