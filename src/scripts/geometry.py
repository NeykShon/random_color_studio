def clip(cell, own, other):
    """Оставляет часть многоугольника, что ближе к own, чем к other."""
    nx, ny = other[0] - own[0], other[1] - own[1]
    limit = nx * (own[0] + other[0]) / 2 + ny * (own[1] + other[1]) / 2
    result = []
    for a, b in zip(cell, cell[1:] + cell[:1]):
        da = nx * a[0] + ny * a[1] - limit
        db = nx * b[0] + ny * b[1] - limit
        if da <= 0:
            result.append(a)
        if da * db < 0:
            t = da / (da - db)
            result.append((a[0] + (b[0] - a[0]) * t,
                           a[1] + (b[1] - a[1]) * t))
    return result
