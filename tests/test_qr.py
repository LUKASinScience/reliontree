"""The terminal QR code for `--remote` / `--lan-test`: size per version, the three finder squares, a refusal when too long.
(The encoder was also decoded with a real QR reader, Apple's CIDetector, for versions 2, 3, 4 and 6.)"""
import pytest

from reliontree import qr


def test_size_follows_the_text_length():
    assert len(qr.encode("http://10.1.2.3:8710/?k=a")) == 25                      # version 2
    assert len(qr.encode("http://192.168.100.100:8921/?k=AAAAAAAAAAAAAAAAAAAAAA")) == 29   # version 3
    assert len(qr.encode("x" * 100)) == 37                                        # version 6, two blocks


def test_finder_squares_and_timing_pattern():
    g = qr.encode("hello")
    n = len(g)
    for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):
        assert g[cy][cx] and not g[cy][cx + 2] and g[cy][cx + 3]                    # centre dark, ring light, border dark
    assert all(g[6][i] == (i % 2 == 0) for i in range(8, n - 8))


def test_too_long_is_refused_and_terminal_has_colour_reset():
    with pytest.raises(ValueError):
        qr.encode("y" * 200)
    assert qr.terminal("hello").endswith("\x1b[0m")
