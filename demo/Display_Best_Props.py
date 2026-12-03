"""Display every lineup prop with a model edge greater than five points."""

import html
import webbrowser
from datetime import datetime
from pathlib import Path

import pandas as pd


DEMO_DIR = Path(__file__).resolve().parent
PROJECTION_DIR = DEMO_DIR / "lineup_projections"
MIN_EDGE_PERCENTAGE_POINTS = 5.0
REQUIRED_COLUMNS = {
    "game_date",
    "game_time_et",
    "team",
    "opponent",
    "player",
    "position",
    "lineup_status",
    "fanduel_points_line",
    "fanduel_over_odds",
    "fanduel_under_odds",
    "fanduel_over_implied_pct",
    "fanduel_under_implied_pct",
    "model_over_edge_pct",
    "model_under_edge_pct",
    "over_chance",
    "under_chance",
    "projected_mean",
    "projected_median",
    "projected_floor",
    "projected_ceiling",
    "projection_error",
}

REPORT_COLUMNS = [
    "side",
    "player",
    "team",
    "opponent",
    "position",
    "game_time_et",
    "fanduel_points_line",
    "projected_mean",
    "american_odds",
    "model_chance_pct",
    "implied_odds_pct",
    "edge_percentage_points",
]


def latest_projection_csv(projection_dir=PROJECTION_DIR):
    """Return the newest ISO-date-named projection CSV."""
    files = sorted(Path(projection_dir).glob("????-??-??.csv"))
    if not files:
        raise FileNotFoundError(
            f"No daily projection CSVs found in {Path(projection_dir)}."
        )
    return files[-1]


def _with_implied_edges(projections):
    """Edge = model chance minus FanDuel's implied probability (vig included)."""
    projections = projections.copy()
    for side in ("over", "under"):
        projections[f"model_{side}_edge_pct"] = pd.to_numeric(
            projections[f"{side}_chance"], errors="coerce"
        ) - pd.to_numeric(projections[f"fanduel_{side}_implied_pct"], errors="coerce")
    return projections


def build_best_props(projections):
    """Return successful Over/Under props with more than five edge points."""
    missing = REQUIRED_COLUMNS.difference(projections.columns)
    if missing:
        raise ValueError(
            f"Projection CSV is missing required columns: {', '.join(sorted(missing))}."
        )

    successful = _with_implied_edges(projections)
    successful = successful[
        successful["projection_error"].fillna("").astype(str).str.strip().eq("")
    ].copy()

    over = successful[
        successful["model_over_edge_pct"] > MIN_EDGE_PERCENTAGE_POINTS
    ].copy()
    over["side"] = "OVER"
    over["american_odds"] = over["fanduel_over_odds"]
    over["model_chance_pct"] = over["over_chance"]
    over["implied_odds_pct"] = over["fanduel_over_implied_pct"]
    over["edge_percentage_points"] = over["model_over_edge_pct"]

    under = successful[
        successful["model_under_edge_pct"] > MIN_EDGE_PERCENTAGE_POINTS
    ].copy()
    under["side"] = "UNDER"
    under["american_odds"] = under["fanduel_under_odds"]
    under["model_chance_pct"] = under["under_chance"]
    under["implied_odds_pct"] = under["fanduel_under_implied_pct"]
    under["edge_percentage_points"] = under["model_under_edge_pct"]

    best = pd.concat([over, under], ignore_index=True)
    return best.sort_values(
        "edge_percentage_points", ascending=False
    )[REPORT_COLUMNS].reset_index(drop=True)


def display_best_props(csv_path=None):
    """Print all qualifying props and any rows the projection skipped."""
    csv_path = Path(csv_path) if csv_path else latest_projection_csv()
    projections = pd.read_csv(csv_path)
    best = build_best_props(projections)
    successful_count = projections[
        projections["projection_error"].fillna("").astype(str).str.strip().eq("")
    ].shape[0]
    failed = projections[
        projections["projection_error"].fillna("").astype(str).str.strip().ne("")
    ]

    game_date = ", ".join(sorted(projections["game_date"].dropna().astype(str).unique()))
    print(f"Projection report: {game_date} ({csv_path})")
    print(
        f"Rows: {len(projections)} | Successful projections: {successful_count} "
        f"| Skipped: {len(failed)} | Qualifying props: {len(best)} "
        f"(edge > {MIN_EDGE_PERCENTAGE_POINTS:.1f}%)"
    )

    if best.empty:
        print("\nNo props met the edge threshold.")
    else:
        printable = best.copy()
        for column in (
            "model_chance_pct",
            "implied_odds_pct",
        ):
            printable[column] = printable[column].map(
                lambda value: "" if pd.isna(value) else f"{value:.1f}%"
            )
        printable["edge_percentage_points"] = printable[
            "edge_percentage_points"
        ].map(lambda value: "" if pd.isna(value) else f"{value:.1f}%")
        for column in ("fanduel_points_line", "projected_mean"):
            printable[column] = printable[column].map(
                lambda value: "" if pd.isna(value) else f"{value:.1f}"
            )
        print("\nQualifying props, sorted by model edge:")
        printable = printable.rename(
            columns={"projected_mean": "projected_pts"}
        )
        print(printable.to_string(index=False))

    if not failed.empty:
        print("\nSkipped projections:")
        print(
            failed[["player", "team", "opponent", "projection_error"]]
            .to_string(index=False)
        )


REPORT_DIR = DEMO_DIR / "reports"

HTML_STYLE = """
body{font-family:Segoe UI,Arial,sans-serif;background:#f4f6f8;color:#1f2933;margin:24px}
h1{margin:0 0 4px}.sub{color:#52606d;margin-bottom:16px}
table{border-collapse:collapse;width:100%;background:#fff;box-shadow:0 1px 3px #0002}
th{background:#1f2933;color:#fff;text-align:left;padding:8px 10px;position:sticky;top:0}
td{padding:7px 10px;border-bottom:1px solid #e4e7eb;white-space:nowrap}
tr:hover td{background:#f0f4f8}
.badge{padding:2px 8px;border-radius:10px;color:#fff;font-weight:600;font-size:12px}
.OVER{background:#2f9e44}.UNDER{background:#d9480f}
.muted{color:#7b8794;font-size:12px}.num{text-align:right}
.bar{background:#e4e7eb;border-radius:4px;width:120px;height:10px;display:inline-block}
.bar i{display:block;height:10px;border-radius:4px;background:#1c7ed6}
.edge{font-weight:600}
.good{color:#2f9e44;background:#ebfbee}
.fbtn{cursor:pointer;font-size:10px;opacity:.7;margin-left:4px}.fbtn:hover{opacity:1}
th.active{background:#1c7ed6}
#popup{display:none;position:absolute;z-index:10;width:250px;background:#fff;border:1px solid #9aa5b1;
box-shadow:0 4px 12px #0003;padding:8px;font-size:13px}
#popup input[type=text],#popup #psearch{width:100%;box-sizing:border-box;padding:4px;margin:6px 0}
#popup button{margin:2px 0;padding:3px 8px;cursor:pointer}
#popup .pbtns{display:flex;flex-direction:column}
#plist{max-height:220px;overflow:auto;border:1px solid #e4e7eb;padding:4px;margin:4px 0}
#popup label{display:block;padding:1px 0;cursor:pointer}
"""

FILTER_SCRIPT = r"""
const table = document.getElementById('props');
const body = table.tBodies[0];
const rows = [...body.rows];
const heads = [...table.tHead.rows[0].cells];
const popup = document.getElementById('popup');
const filters = {};
const cellText = (row, c) => (row.cells[c].dataset.f ?? row.cells[c].textContent).trim();
const cellNum = (row, c) => row.cells[c].dataset.v === undefined ? NaN : parseFloat(row.cells[c].dataset.v);

function apply() {
  let shown = 0;
  for (const row of rows) {
    const ok = Object.entries(filters).every(([c, allowed]) => allowed.has(cellText(row, c)));
    row.style.display = ok ? '' : 'none';
    if (ok) shown++;
  }
  heads.forEach((th, c) => th.classList.toggle('active', c in filters));
  document.getElementById('count').textContent = shown + ' of ' + rows.length;
}

function matches(query, text, num) {
  const m = query.match(/^(>=|<=|>|<|=)\s*(-?\d+(?:\.\d+)?)$/);
  if (m && !Number.isNaN(num)) {
    const n = parseFloat(m[2]);
    return {'>': num > n, '<': num < n, '>=': num >= n, '<=': num <= n, '=': num === n}[m[1]];
  }
  return text.toLowerCase().includes(query);
}

function distinct(c) {
  const map = new Map();
  rows.forEach(r => { const t = cellText(r, c); if (!map.has(t)) map.set(t, cellNum(r, c)); });
  const numeric = [...map.values()].every(v => !Number.isNaN(v));
  return [...map.entries()].sort((a, b) => numeric ? a[1] - b[1] : a[0].localeCompare(b[0]));
}

function sortRows(c, dir) {
  const sign = dir === 'asc' ? 1 : -1;
  const numeric = rows.every(r => !Number.isNaN(cellNum(r, c)));
  rows.sort((a, b) => sign * (numeric ? cellNum(a, c) - cellNum(b, c)
                                      : cellText(a, c).localeCompare(cellText(b, c))));
  rows.forEach(r => body.append(r));
}

function openPopup(c, anchor) {
  const items = distinct(c);
  let checked = new Set(c in filters ? filters[c] : items.map(i => i[0]));
  popup.innerHTML = `
    <div class="pbtns">
      <button data-s="asc">Sort A→Z / smallest first</button>
      <button data-s="desc">Sort Z→A / largest first</button>
    </div>
    <input id="psearch" placeholder="Search value, or type >20">
    <label><input type="checkbox" id="pall"> (Select All)</label>
    <div id="plist"></div>
    <div class="pbtns"><button id="pok">OK</button><button id="pclear">Clear filter</button></div>`;
  const list = popup.querySelector('#plist');
  const search = popup.querySelector('#psearch');
  const all = popup.querySelector('#pall');
  const visible = () => {
    const q = search.value.trim().toLowerCase();
    return items.filter(([t, n]) => !q || matches(q, t, n));
  };
  const sync = () => {
    const vis = visible();
    all.checked = vis.length > 0 && vis.every(([t]) => checked.has(t));
  };
  const render = () => {
    list.innerHTML = '';
    visible().forEach(([t]) => {
      const label = document.createElement('label');
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.checked = checked.has(t);
      box.addEventListener('change', () => { box.checked ? checked.add(t) : checked.delete(t); sync(); });
      label.append(box, ' ' + (t || '(Blanks)'));
      list.append(label);
    });
    sync();
  };
  search.addEventListener('input', () => {
    checked = new Set((search.value.trim() ? visible() : items).map(i => i[0]));
    render();
  });
  all.addEventListener('change', () => {
    visible().forEach(([t]) => all.checked ? checked.add(t) : checked.delete(t));
    render();
  });
  popup.querySelectorAll('[data-s]').forEach(b => b.addEventListener('click', () => {
    sortRows(c, b.dataset.s);
    popup.style.display = 'none';
  }));
  popup.querySelector('#pok').addEventListener('click', () => {
    if (checked.size === items.length) delete filters[c]; else filters[c] = new Set(checked);
    popup.style.display = 'none';
    apply();
  });
  popup.querySelector('#pclear').addEventListener('click', () => {
    delete filters[c];
    popup.style.display = 'none';
    apply();
  });
  const r = anchor.getBoundingClientRect();
  popup.style.display = 'block';
  popup.style.left = Math.max(0, Math.min(window.scrollX + r.left,
    window.scrollX + document.documentElement.clientWidth - 270)) + 'px';
  popup.style.top = (window.scrollY + r.bottom) + 'px';
  render();
  search.focus();
}

heads.forEach((th, c) => th.querySelector('.fbtn').addEventListener('click', e => {
  e.stopPropagation();
  openPopup(c, th);
}));
document.addEventListener('click', e => {
  if (!e.composedPath().includes(popup)) popup.style.display = 'none';
});
apply();
"""


def _num(value, fmt="{:.1f}", suffix=""):
    if pd.isna(value):
        return ""
    return fmt.format(value) + suffix


def _odds(value):
    if pd.isna(value):
        return ""
    return f"{int(value):+d}"


def build_html_report(best, failed, game_date, csv_path):
    """Return a self-contained, readable HTML page for the qualifying props."""
    esc = html.escape
    rows = []
    for row in best.itertuples(index=False):
        edge = row.edge_percentage_points
        edge_text = _num(edge, suffix="%")
        bar_width = min(max(edge, 0), 60) / 60 * 100
        rows.append(
            "<tr>"
            + _td(str(row.player), inner=f"<b>{esc(str(row.player))}</b> "
                  f"<span class='muted'>{esc(str(row.position))}</span>")
            + _team_cell(row.team, row.opponent)
            + _time_cell(row.game_time_et)
            + _td(row.side, inner=f"<span class='badge {row.side}'>{row.side}</span>")
            + _td(_num(row.fanduel_points_line), row.fanduel_points_line, "num")
            + _td(_odds(row.american_odds), row.american_odds, "num")
            + _td(_num(row.projected_mean), row.projected_mean, "num",
                  inner=f"<b>{_num(row.projected_mean)}</b>")
            + _td(_num(row.model_chance_pct, suffix="%"), row.model_chance_pct, "num")
            + _td(_num(row.implied_odds_pct, suffix="%"), row.implied_odds_pct, "num")
            + _td(edge_text, edge, inner=f"<span class='edge'>{edge_text}</span> "
                  f"<span class='bar'><i style='width:{bar_width:.0f}%'></i></span>")
            + "</tr>"
        )
    headers = [
        "Player", "Team", "Game time", "Pick", "Line", "Odds",
        "Projected pts", "Model chance", "Implied odds", "Edge",
    ]
    return _html_page(
        f"Best FanDuel points props – {game_date}",
        f"{len(best)} props with model edge &gt; {MIN_EDGE_PERCENTAGE_POINTS:.0f}% · "
        f"source: {esc(Path(csv_path).name)}",
        headers, rows, failed,
    )


def _time_key(text):
    try:
        return datetime.strptime(text.replace(" ET", "").strip(), "%I:%M %p")
    except ValueError:
        return None


def _td(text, value=None, cls="", inner=None):
    """Table cell; data-f is the filter text and data-v the numeric sort value."""
    attrs = f" class='{cls}'" if cls else ""
    if value is not None and not pd.isna(value):
        attrs += f" data-v='{value}'"
    shown = html.escape(text) if inner is None else inner
    return f"<td{attrs} data-f='{html.escape(text, quote=True)}'>{shown}</td>"


def _team_cell(team, opponent):
    return _td(
        str(team),
        inner=f"{html.escape(str(team))} "
        f"<span class='muted'>vs {html.escape(str(opponent))}</span>",
    )


def _time_cell(game_time):
    parsed = _time_key(str(game_time))
    minutes = parsed.hour * 60 + parsed.minute if parsed else None
    return _td(str(game_time), minutes)


def _html_page(title, subtitle, headers, rows, failed):
    """Assemble a page whose table headers carry Excel-style filter menus."""
    esc = html.escape
    skipped = ""
    if not failed.empty:
        items = "".join(
            f"<li>{esc(str(r.player))} ({esc(str(r.team))}): {esc(str(r.projection_error))}</li>"
            for r in failed.itertuples(index=False)
        )
        skipped = f"<h3>Skipped projections ({len(failed)})</h3><ul>{items}</ul>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{esc(title)}</title><style>{HTML_STYLE}</style></head><body>"
        f"<h1>{esc(title)}</h1>"
        f"<div class='sub'>{subtitle} · showing <span id='count'></span> · "
        "click ▼ on a column to filter (search a value, or type &gt;20 / &lt;=-110) or sort</div>"
        "<table id='props'><thead><tr>"
        + "".join(f"<th>{h} <span class='fbtn'>▼</span></th>" for h in headers)
        + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
        + "<div id='popup'></div>"
        + skipped + f"<script>{FILTER_SCRIPT}</script></body></html>"
    )


def build_all_projections_html(projections, game_date, csv_path):
    """Return a filterable page with every successfully projected player."""
    esc = html.escape
    failed = projections[
        projections["projection_error"].fillna("").astype(str).str.strip().ne("")
    ]
    ok = _with_implied_edges(projections.drop(failed.index))
    ok["_edge"] = ok[["model_over_edge_pct", "model_under_edge_pct"]].max(axis=1)
    ok = ok.sort_values("_edge", ascending=False)

    def edge_cell(value):
        text = _num(value, suffix="%")
        cls = "num edge good" if value > MIN_EDGE_PERCENTAGE_POINTS else "num edge"
        return _td(text, value, cls)

    rows = []
    for row in ok.itertuples(index=False):
        rows.append(
            "<tr>"
            + _td(str(row.player), inner=f"<b>{esc(str(row.player))}</b> "
                  f"<span class='muted'>{esc(str(row.position))}</span>")
            + _team_cell(row.team, row.opponent)
            + _time_cell(row.game_time_et)
            + _td(_num(row.fanduel_points_line), row.fanduel_points_line, "num")
            + _td(_num(row.projected_mean), row.projected_mean, "num",
                  inner=f"<b>{_num(row.projected_mean)}</b>")
            + _td(_odds(row.fanduel_over_odds), row.fanduel_over_odds, "num")
            + _td(_odds(row.fanduel_under_odds), row.fanduel_under_odds, "num")
            + _td(_num(row.over_chance, suffix="%"), row.over_chance, "num")
            + _td(_num(row.under_chance, suffix="%"), row.under_chance, "num")
            + edge_cell(row.model_over_edge_pct)
            + edge_cell(row.model_under_edge_pct)
            + "</tr>"
        )
    headers = [
        "Player", "Team", "Game time", "Line", "Projected pts", "Over odds",
        "Under odds", "Over chance", "Under chance", "Over edge", "Under edge",
    ]
    return _html_page(
        f"All FanDuel points projections – {game_date}",
        f"{len(ok)} projected players · edges above "
        f"{MIN_EDGE_PERCENTAGE_POINTS:.0f}% highlighted · source: {esc(Path(csv_path).name)}",
        headers, rows, failed,
    )


def write_html_report(csv_path=None, output_dir=REPORT_DIR):
    """Write the HTML report next to the data and return its path."""
    csv_path = Path(csv_path) if csv_path else latest_projection_csv()
    projections = pd.read_csv(csv_path)
    best = build_best_props(projections)
    failed = projections[
        projections["projection_error"].fillna("").astype(str).str.strip().ne("")
    ]
    game_date = ", ".join(sorted(projections["game_date"].dropna().astype(str).unique()))
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    out = output_dir / f"best_props_{csv_path.stem}.html"
    out.write_text(build_html_report(best, failed, game_date, csv_path), encoding="utf-8")
    return out


def write_all_projections_report(csv_path=None, output_dir=REPORT_DIR):
    """Write the page listing every projected player and return its path."""
    csv_path = Path(csv_path) if csv_path else latest_projection_csv()
    projections = pd.read_csv(csv_path)
    game_date = ", ".join(sorted(projections["game_date"].dropna().astype(str).unique()))
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    out = output_dir / f"all_projections_{csv_path.stem}.html"
    out.write_text(
        build_all_projections_html(projections, game_date, csv_path), encoding="utf-8"
    )
    return out


def main():
    display_best_props()
    for report in (write_html_report(), write_all_projections_report()):
        print(f"HTML report: {report}")
        webbrowser.open(report.as_uri())


if __name__ == "__main__":
    main()
