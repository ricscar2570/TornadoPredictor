"""Offline geographical explorer of observed counts, never model scores."""
import json
from pathlib import Path
from calendar import month_abbr
import h3
from .spatial import region
from .pipeline import expand


def render(path, rows):
    labels = expand(rows)
    shapes = []
    for cell in region():
        points = " ".join(f"{(lon+104)*20:.2f},{(48-lat)*25:.2f}"
                          for lat, lon in h3.cell_to_boundary(cell))
        lat, lon = h3.cell_to_latlng(cell)
        counts = [sum(labels.get((year, m, cell), 0) for year in range(2015, 2025))
                  for m in range(1, 13)]
        shapes.append(f'<polygon points="{points}" tabindex="0" data-id="{cell}" '
                      f'data-center="{lat:.2f}° N · {-lon:.2f}° W" data-values="{json.dumps([sum(counts)]+counts)}"/>')
    options = "".join(f'<option value="{i}">{m}</option>'
                      for i, m in enumerate(["All months", *month_abbr[1:]]))
    template = PathTemplate.read_text(encoding="utf-8")
    path.write_text(template.replace("<!--OPTIONS-->", options).replace("<!--CELLS-->", "".join(shapes)),
                    encoding="utf-8")


PathTemplate = Path(__file__).with_name("map.html")
