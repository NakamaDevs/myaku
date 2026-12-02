"""Generate native Alfred JSON from the Claude Design layout direction."""

import json
from pathlib import Path


def label(text="", id=None, size=12, weight="regular", colour="labelColor", **extra):
    result = {
        "type": "label",
        "text": text,
        "font": {"size": size, "weight": weight},
        "colour": colour,
        **extra,
    }
    if id:
        result["id"] = id
    return result


def view(children, layout="inline", **extra):
    return {"type": "view", "layout": layout, "components": children, **extra}


def sort_button(text, id, key, shortcut):
    styles = {}
    for name, sort in [
        ("sortCPU", "cpu_percent"),
        ("sortMemory", "footprint_bytes"),
        ("sortWrites", "disk_write_bytes_per_second"),
    ]:
        styles[name + "Tab"] = {
            "background": "controlBackgroundColor" if sort == key else None,
            "border": {"width": 1 if sort == key else 0, "colour": "separatorColor"},
        }
    styles["processTitle"] = {"text": "Sorting by " + text.lower() + "…"}
    button = {
        "type": "button",
        "id": id,
        "text": text,
        "bordered": False,
        "shortcut": shortcut,
        "font": {"size": 12, "weight": "medium"},
        "contenttintcolour": "secondaryLabelColor",
        "tooltip": "Sort processes by " + text.lower() + " (" + shortcut + ")",
        "events": [
            {
                "triggers": "actioned",
                "action": {
                    "type": "json",
                    "src": {
                        "update": {"ids": styles},
                        "pulse": {"args": ["--alfred", key], "now": True},
                    },
                },
            }
        ],
    }
    return view(
        [button],
        layout="stack",
        id=id + "Tab",
        padding=2,
        cornerradius=5,
        background="controlBackgroundColor" if key == "footprint_bytes" else None,
        constraints={"size": {"width": 78, "height": 30}},
    )


def card(title, id, bar=None):
    children = [
        label(title, size=11, colour="secondaryLabelColor"),
        label("—", id + "Value", size=20, weight="semibold"),
    ]
    if bar:
        children.append(
            {
                "type": "progress",
                "id": bar,
                "progress": 0,
                "thickness": 4,
                "colour": "labelColor",
                "constraints": {"size": {"height": 8}},
            }
        )
    else:
        children.append(view([], constraints={"size": {"height": 8}}))
    children.append(label("Sampling…", id + "Detail", size=10, colour="secondaryLabelColor"))
    return view(
        children, direction="vertical", spacing=5, padding=10, constraints={"size": {"height": 96}}
    )


header = view(
    [
        view(
            [
                label("Myaku", "appName", size=16, weight="semibold"),
                label("CPU, memory & I/O", size=11, colour="secondaryLabelColor"),
            ],
            direction="vertical",
            spacing=1,
            constraints={"region": "centre"},
        ),
        label(
            "Sampling…",
            "liveStatus",
            size=11,
            colour="secondaryLabelColor",
            textalign="right",
            constraints={"region": "right", "size": {"width": 150}},
        ),
    ],
    layout="border",
    constraints={"size": {"height": 38}},
)

banner = view(
    [
        label(
            "Reading memory pressure…",
            "statusTitle",
            size=13,
            weight="semibold",
            colour="systemOrangeColor",
        ),
        label(
            "First sample arrives in about one second.",
            "statusDetail",
            size=11,
            colour="secondaryLabelColor",
        ),
    ],
    direction="vertical",
    spacing=4,
    padding=10,
    cornerradius=8,
    background="controlBackgroundColor",
    border={"width": 1, "colour": "separatorColor"},
)

cards = view(
    [
        card("CPU", "cpu", "cpuBar"),
        card("Compressed", "memory", "memoryBar"),
        card("Swap used", "swap"),
        card("Writes", "writes"),
    ],
    layout="grid",
    cols=4,
    rows=1,
    spacing=8,
    border={"width": 1, "colour": "separatorColor"},
    cornerradius=6,
)

tabs = view(
    [
        label(
            "Processes · memory ↓",
            "processTitle",
            size=13,
            weight="semibold",
            constraints={"region": "centre"},
        ),
        view(
            [
                sort_button("CPU", "sortCPU", "cpu_percent", "⌘1"),
                sort_button("Memory", "sortMemory", "footprint_bytes", "⌘2"),
                sort_button("Writes", "sortWrites", "disk_write_bytes_per_second", "⌘3"),
            ],
            spacing=2,
            padding=3,
            cornerradius=7,
            background="#80808022",
            constraints={"region": "right"},
        ),
    ],
    layout="border",
    constraints={"size": {"height": 36}},
)


def columns(heading=False):
    names = [
        ("CPU", "processCPU", 72),
        ("Footprint", "processMemory", 96),
        ("MiB/s writes", "processWrites", 88),
    ]
    return view(
        [
            label(
                text if heading else "—",
                None if heading else id,
                size=10 if heading else 12,
                colour="secondaryLabelColor" if heading else "labelColor",
                textalign="right",
                constraints={"size": {"width": width}},
            )
            for text, id, width in names
        ],
        spacing=8,
        constraints={"region": "right"},
    )


table_header = view(
    [
        label(
            "PROCESS / PID", size=10, colour="secondaryLabelColor", constraints={"region": "centre"}
        ),
        columns(True),
    ],
    layout="border",
    padding=6,
    constraints={"size": {"height": 24}},
)
row = view(
    [
        view(
            [
                label("", "processName", size=12, weight="medium"),
                label("", "processPID", size=10, colour="secondaryLabelColor"),
            ],
            direction="vertical",
            spacing=2,
            constraints={"region": "centre"},
        ),
        columns(),
    ],
    layout="border",
    padding=6,
)
table = {
    "id": "processes",
    "type": "dataview",
    "placeholder": "Sampling process activity…",
    "constraints": {"region": "centre"},
    "cell": {"height": 42, "root": row},
    "behaviour": {"selection": {"allowempty": True}},
    "data": {"type": "basic", "src": []},
}

footer = view(
    [
        label("", "coverage", size=10, colour="secondaryLabelColor"),
        label(
            "Footprint includes compressed/swapped allocations, not resident RAM. CPU: 100% = one core.",
            size=10,
            colour="secondaryLabelColor",
            linebreak="wordwrap",
        ),
        label("", "sampleNote", size=10, colour="secondaryLabelColor"),
    ],
    direction="vertical",
    spacing=5,
    constraints={"region": "bottom", "size": {"height": 62}},
)

ui = {
    "bundleid": "dev.nakamadevs.myaku",
    "pulse": {
        "src": "myaku",
        "args": ["--alfred", "footprint_bytes"],
        "now": True,
        "interval": 4,
        "intervalmode": "delay",
    },
    "window": {
        "title": "Myaku",
        "padding": 16,
        "size": {"width": 680, "height": 620},
        "root": view(
            [
                view(
                    [header, banner, cards, tabs, table_header],
                    direction="vertical",
                    spacing=10,
                    constraints={"region": "top"},
                ),
                table,
                footer,
            ],
            layout="border",
            spacing=8,
        ),
    },
}
Path(__file__).resolve().parents[1].joinpath("Myaku.alfredui/ui.json").write_text(
    json.dumps(ui, indent=2, ensure_ascii=False) + "\n"
)
