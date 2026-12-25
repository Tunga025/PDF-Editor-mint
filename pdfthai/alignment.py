"""Which ink belongs to which letter of a line that has been read."""
import math

import uharfbuzz as hb

from . import fonts

USUAL_WIDTH = 0.55   # in ems, for letters that the font used for comparison does not have
SPACE = 0.17         # in ems; a wider gap is a space
SPACE_IN_NUMBER = 0.32
CROWDED = 1.1        # in letters; ink wider than this may hold several that touch
TOUCHING = 0.02      # what it costs to cut through ink


class Alignment:
    """Places the letters of a line on its ink so that their widths agree best with those of a font.

    clusters are the letters with their marks, inked the stretches of columns with ink, [(first, end), …].
    """

    def __init__(self, clusters, inked):
        self.clusters, self.inked = clusters, inked
        self.widths = [_width(cluster) for cluster in clusters]
        self.em = self._size()
        self.wide = {n for n, gap in enumerate(self._gaps()) if gap >= self._space()}

    def _gaps(self) -> list:
        return [b - a for (_, a), (b, _) in zip(self.inked, self.inked[1:])]

    def _usual_gap(self):
        gaps = sorted(self._gaps())
        return gaps[len(gaps) // 2] if gaps else 0

    def _space(self):
        return max(SPACE * self.em, 2.2 * self._usual_gap(), 2)

    def _size(self) -> float:
        """The size of the letters in dots. The spaces are found with its help and don't count for it."""
        total, em = max(0.1, sum(self.widths)), 0.0
        for _ in range(3):
            self.em = em
            spaces = sum(gap - self._usual_gap() for gap in self._gaps() if em and gap >= self._space())
            em = (self.inked[-1][1] - self.inked[0][0] - spaces) / total
        return em

    def edges(self) -> tuple[list[int], list[int]]:
        """(where each letter starts and at last where the line ends, the letters before which there is a space)"""
        cuts = self._possible_cuts()
        best = [{0: (0.0, None)}]
        for width in self.widths:
            best.append(self._step(best[-1], cuts, width))
        last = len(cuts) - 1
        if last not in best[-1]:
            return self._even_edges(), []
        way = [last]
        for reached in reversed(best[1:]):
            way.append(reached[way[-1]][1])
        way.reverse()
        edges = [cuts[n][0] for n in way]
        return edges, [k for k, n in enumerate(way) if cuts[n][2] and 0 < k < len(self.widths) and self._parts(k, edges[k])]

    def _parts(self, k, x) -> bool:
        """Whether the wide gap at x parts words. Figures of equal width leave much room beside a 1."""
        if not (self.clusters[k - 1].isdigit() and self.clusters[k].isdigit()):
            return True
        gap = next(b - a for (_, a), (b, _) in zip(self.inked, self.inked[1:]) if a <= x <= b)
        return gap > SPACE_IN_NUMBER * self.em

    def _possible_cuts(self) -> list:
        """[(column, position when all spaces are taken out, whether it is a space, cost), …]"""
        usual, taken_out = self._usual_gap(), 0
        out = [(self.inked[0][0], self.inked[0][0], False, 0.0)]
        for n, (a, b) in enumerate(self.inked):
            step = max(1, round(self.em / 12))
            if b - a > CROWDED * USUAL_WIDTH * self.em:
                out += [(x, x - taken_out, False, TOUCHING) for x in range(a + step, b, step)]
            if n + 1 == len(self.inked):
                out.append((b, b - taken_out, False, 0.0))
                continue
            gap = self.inked[n + 1][0] - b
            space = n in self.wide
            taken_out += gap - usual if space else 0
            out.append(((b + self.inked[n + 1][0]) // 2, b + (usual if space else gap) / 2 - taken_out + (gap - usual if space else 0), space, 0.0))
        return out

    def _step(self, reached, cuts, width) -> dict:
        """From every cut that is reached go one letter on: {cut: (cost, cut before)}."""
        wanted, out = width * self.em, {}
        for start, (cost, _) in reached.items():
            for end in range(start + 1, len(cuts)):
                found = cuts[end][1] - cuts[start][1]
                if found > 2.2 * wanted + 0.4 * self.em:
                    break
                total = cost + ((found - wanted) / self.em) ** 2 + cuts[end][3]
                if total < out.get(end, (math.inf,))[0]:
                    out[end] = total, start
                if cuts[end][2]:
                    break  # no letter reaches across a space
        return out

    def _even_edges(self) -> list:
        """Where the letters would be if nothing but their widths were known."""
        x, share = self.inked[0][0], (self.inked[-1][1] - self.inked[0][0]) / max(0.1, sum(self.widths))
        edges = [x]
        for width in self.widths:
            x += width * share
            edges.append(round(x))
        return edges


def _width(cluster) -> float:
    """The width of a letter in ems."""
    path = str(fonts.BUNDLED / f"{fonts.DEFAULT_FAMILY}-Regular.ttf")
    if any(ord(char) not in fonts.coverage(path, 0) for char in cluster):
        return 1.0 if ord(cluster[0]) > 0x2E7F else USUAL_WIDTH
    font, units = fonts.hb_font(path, 0)
    buffer = hb.Buffer()
    buffer.add_str(cluster)
    buffer.guess_segment_properties()
    hb.shape(font, buffer)
    return max(0.1, sum(place.x_advance for place in buffer.glyph_positions) / units)
