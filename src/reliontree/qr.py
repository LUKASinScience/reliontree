"""A small QR code encoder (byte mode, error correction L, versions 1-6 = up to 106 bytes) for the address that
`watch --remote` / `--lan-test` print, so a phone can scan it from the terminal. Pure stdlib; the layout follows ISO 18004."""

_ECC_PER_BLOCK = (7, 10, 15, 20, 26, 18)     # error-correction codewords per block, versions 1..6, level L
_BLOCKS = (1, 1, 1, 1, 1, 2)                 # number of blocks, versions 1..6, level L


def _raw_modules(ver):
    n = (16 * ver + 128) * ver + 64
    if ver >= 2:
        k = ver // 7 + 2
        n -= (25 * k - 10) * k - 55
    return n


def _rs_divisor(deg):
    poly, root = [0] * (deg - 1) + [1], 1
    for _ in range(deg):
        for j in range(deg):
            poly[j] = _gf_mul(poly[j], root) ^ (poly[j + 1] if j + 1 < deg else 0)
        root = _gf_mul(root, 2)
    return poly


def _gf_mul(x, y):
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _rs_remainder(data, divisor):
    out = [0] * len(divisor)
    for b in data:
        f = b ^ out.pop(0)
        out.append(0)
        for i, c in enumerate(divisor):
            out[i] ^= _gf_mul(c, f)
    return out


def _mask_hit(m, x, y):
    return [(x + y) % 2 == 0, y % 2 == 0, x % 3 == 0, (x + y) % 3 == 0, (x // 3 + y // 2) % 2 == 0,
            x * y % 2 + x * y % 3 == 0, (x * y % 2 + x * y % 3) % 2 == 0, ((x + y) % 2 + x * y % 3) % 2 == 0][m]


def encode(text):
    """Rows of booleans (True = dark) for `text`; ValueError when it is longer than version 6 holds."""
    data = text.encode("utf-8")
    ver = next((v for v in range(1, 7) if _raw_modules(v) // 8 - _ECC_PER_BLOCK[v - 1] * _BLOCKS[v - 1] >= len(data) + 2), None)
    if ver is None:
        raise ValueError("address too long for the terminal QR code (%d bytes)" % len(data))
    cap = _raw_modules(ver) // 8 - _ECC_PER_BLOCK[ver - 1] * _BLOCKS[ver - 1]
    bits = "0100" + format(len(data), "08b") + "".join(format(b, "08b") for b in data)
    bits += "0" * min(4, cap * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    pad = 0xEC
    while len(words) < cap:
        words.append(pad)
        pad ^= 0xEC ^ 0x11
    nb, ecc_len, raw = _BLOCKS[ver - 1], _ECC_PER_BLOCK[ver - 1], _raw_modules(ver) // 8
    short_n, short_len, blocks, k, div = nb - raw % nb, raw // nb, [], 0, _rs_divisor(ecc_len)
    for i in range(nb):
        dat = words[k:k + short_len - ecc_len + (0 if i < short_n else 1)]
        k += len(dat)
        ecc = _rs_remainder(dat, div)
        blocks.append(dat + ([0] if i < short_n else []) + ecc)
    final = [b[i] for i in range(len(blocks[0])) for j, b in enumerate(blocks) if i != short_len - ecc_len or j >= short_n]
    size = ver * 4 + 17
    mod = [[False] * size for _ in range(size)]
    fn = [[False] * size for _ in range(size)]

    def put(x, y, dark):
        mod[y][x] = dark
        fn[y][x] = True

    for i in range(size):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                if 0 <= cx + dx < size and 0 <= cy + dy < size:
                    put(cx + dx, cy + dy, max(abs(dx), abs(dy)) not in (2, 4))
    if ver >= 2:
        n = ver // 7 + 2
        step = (ver * 4 + n * 2 + 1) // (n * 2 - 2) * 2
        pos = list(reversed([size - 7 - i * step for i in range(n - 1)] + [6]))
        for i, px in enumerate(pos):
            for j, py in enumerate(pos):
                if (i == 0 and j == 0) or (i == 0 and j == n - 1) or (i == n - 1 and j == 0):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        put(px + dx, py + dy, max(abs(dx), abs(dy)) != 1)

    def format_bits(mask):
        d = (1 << 3) | mask      # level L = 01
        r = d
        for _ in range(10):
            r = (r << 1) ^ ((r >> 9) * 0x537)
        return ((d << 10) | r) ^ 0x5412

    def draw_format(mask):
        b = format_bits(mask)
        g = lambda i: (b >> i) & 1 == 1
        for i in range(6):
            put(8, i, g(i))
        put(8, 7, g(6)); put(8, 8, g(7)); put(7, 8, g(8))
        for i in range(9, 15):
            put(14 - i, 8, g(i))
        for i in range(8):
            put(size - 1 - i, 8, g(i))
        for i in range(8, 15):
            put(8, size - 15 + i, g(i))
        put(8, size - 8, True)

    draw_format(0)
    i = 0
    for right in range(size - 1, 0, -2):
        if right <= 6:
            right -= 1
        for vert in range(size):
            for j in range(2):
                x = right - j
                y = size - 1 - vert if ((right + 1) & 2) == 0 else vert
                if not fn[y][x] and i < len(final) * 8:
                    mod[y][x] = (final[i >> 3] >> (7 - (i & 7))) & 1 == 1
                    i += 1

    def penalty(g):
        p = 0
        for rows in (g, [list(c) for c in zip(*g)]):
            for row in rows:
                run = 1
                for a, b in zip(row, row[1:]):
                    run = run + 1 if a == b else 1
                    if run == 5:
                        p += 3
                    elif run > 5:
                        p += 1
        for y in range(size - 1):
            for x in range(size - 1):
                if g[y][x] == g[y][x + 1] == g[y + 1][x] == g[y + 1][x + 1]:
                    p += 3
        dark = sum(map(sum, g))
        return p + abs(dark * 20 - size * size * 10) // (size * size) * 10

    best = None
    for m in range(8):
        g = [[mod[y][x] ^ (not fn[y][x] and _mask_hit(m, x, y)) for x in range(size)] for y in range(size)]
        s = penalty(g)
        if best is None or s < best[0]:
            best = (s, m, g)
    mod = best[2]
    draw_format(best[1])
    return mod


def terminal(text, quiet=2):
    """The QR code as lines of text: black on white with half-block characters, readable on dark and light terminals."""
    g = encode(text)
    size = len(g)
    pad = [[False] * (size + 2 * quiet) for _ in range(quiet)]
    rows = pad + [[False] * quiet + r + [False] * quiet for r in g] + pad
    if len(rows) % 2:
        rows.append([False] * len(rows[0]))
    out = []
    for y in range(0, len(rows), 2):
        line = "".join(" ▀▄█"[(2 if b else 0) + (1 if a else 0)] for a, b in zip(rows[y], rows[y + 1]))
        out.append("\x1b[30;47m" + line + "\x1b[0m")
    return "\n".join(out)


def svg(text, quiet=4, scale=8):
    """The QR code as an inline SVG string (black on white), for the browser page."""
    g = encode(text)
    n = len(g) + 2 * quiet
    cells = "".join("M%d %dh1v1h-1z" % (x + quiet, y + quiet) for y, r in enumerate(g) for x, b in enumerate(r) if b)
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" shape-rendering="crispEdges">'
            '<rect width="100%%" height="100%%" fill="#fff"/><path d="%s" fill="#000"/></svg>') % (n, n, n * scale, n * scale, cells)
