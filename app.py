"""ToolTrack: a self-contained workshop inventory demo.

Run with ``python app.py`` and open http://127.0.0.1:8000. If that port is in
use, choose another with ``PORT=8001 python app.py``.
The app uses only the Python standard library and stores its data in
``tooltrack_data.json`` beside this file. Demo logins use
``ToolTrack123!``; the admin account is admin@tooltrack.local.
"""

from __future__ import annotations

import csv
import base64
import binascii
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import threading
from datetime import date, datetime, timedelta
from errno import EADDRINUSE
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


HOST = "127.0.0.1"
PORT = int(os.environ.get("PORT", "8000"))
DATA_FILE = Path(__file__).with_name("tooltrack_data.json")
IMAGE_DIR = Path(__file__).with_name("tooltrack_images")
LOCK = threading.RLock()
PASSWORD_ITERATIONS = 310_000
DEMO_PASSWORD = "ToolTrack123!"
SESSIONS = {}

USERS = [
    {"id": "admin", "name": "Workshop Admin", "role": "admin", "email": "admin@tooltrack.local", "phone": "09170000001"},
    {"id": "juan", "name": "Juan dela Cruz", "role": "borrower", "email": "juan@tooltrack.local", "phone": "09170000002"},
    {"id": "maria", "name": "Maria Santos", "role": "borrower", "email": "maria@tooltrack.local", "phone": "09170000003"},
    {"id": "pedro", "name": "Pedro Reyes", "role": "borrower", "email": "pedro@tooltrack.local", "phone": "09170000004"},
    {"id": "ana", "name": "Ana Lim", "role": "borrower", "email": "ana@tooltrack.local", "phone": "09170000005"},
]

PHOTO_URLS = {
    "Hand tools": "https://images.unsplash.com/photo-1504148455328-c376907d081c?auto=format&fit=crop&w=800&q=80",
    "Power tools": "https://images.unsplash.com/photo-1581092160562-40aa08e78837?auto=format&fit=crop&w=800&q=80",
    "Shop equipment": "https://images.unsplash.com/photo-1581783898377-1c85bf937427?auto=format&fit=crop&w=800&q=80",
    "Measuring & marking": "https://images.unsplash.com/photo-1530124566582-a618bc2615dc?auto=format&fit=crop&w=800&q=80",
    "Safety equipment": "https://images.unsplash.com/photo-1581092334651-ddf26d9a09d0?auto=format&fit=crop&w=800&q=80",
}

TOOL_PICTURES = {
    "hammer": "🔨", "mallet": "🔨", "screwdriver": "🪛", "pliers": "🗜️",
    "wrench": "🔧", "allen": "🗝️", "hex key": "🗝️", "saw": "🪚",
    "chisel": "🪛", "hand plane": "🪵", "tape measure": "📏", "steel ruler": "📏",
    "combination square": "📐", "spirit level": "📐", "utility knife": "🔪",
    "cutter": "🔪", "file": "🪒", "rasp": "🪒", "clamp": "🗜️",
    "drill": "🛠️", "grinder": "⚙️", "circular saw": "🪚", "jigsaw": "🪚",
    "sander": "🪵", "planer": "🪵", "router": "🪛", "heat gun": "♨️",
    "impact driver": "⚡", "workbench": "🧰", "vise": "🗜️", "lathe": "⚙️",
    "welding": "🥽", "helmet": "⛑️", "compressor": "💨", "spray gun": "🎨",
    "tool cabinet": "🗄️", "storage rack": "🗄️", "pegboard": "🧰",
    "caliper": "📏", "multimeter": "📟", "marking gauge": "📐",
    "scriber": "✏️", "pencil": "✏️", "chalk line": "📏", "center punch": "📍",
    "face shield": "🛡️", "gloves": "🧤", "respirator": "😷", "dust masks": "😷",
    "ear muffs": "🎧", "ear plugs": "🎧", "safety shoes": "🥾", "first aid": "🧰",
    "fire extinguisher": "🧯", "apron": "🥼", "coveralls": "🥼",
    "extension cord": "🔌",
    "power strip": "🔌", "work light": "🔦", "lubricant": "🛢️", "fastener": "🔩",
    "adhesive": "🧴", "epoxy": "🧴", "tape": "📏",
}

TOOL_LESSONS = {
    "hammer": ("Drive nails and pull them out with the claw.", "Use the flat face to strike; use the claw to remove nails."),
    "mallet": ("Tap parts into place without marking the surface.", "The soft face reduces dents on wood and other finished surfaces."),
    "screwdriver": ("Turn slotted and Phillips-head screws.", "Match the tip to the screw head to avoid slipping."),
    "pliers": ("Grip, bend, twist, or cut wire and small parts.", "Choose the jaw type that matches the job; never use pliers as a wrench."),
    "wrench": ("Turn nuts and bolts.", "Choose the correct size and pull steadily; avoid extending the handle."),
    "allen": ("Tighten or loosen hex-socket screws.", "Push the correct hex key fully into the socket before turning."),
    "hex key": ("Tighten or loosen hex-socket screws.", "Push the correct hex key fully into the socket before turning."),
    "saw": ("Cut material by drawing or pushing a toothed blade.", "Secure the workpiece and keep hands clear of the blade path."),
    "chisel": ("Pare or shape wood with a sharp beveled edge.", "Clamp the work and cut away from your body."),
    "hand plane": ("Shave thin layers from wood to flatten or smooth it.", "Take light cuts and keep the blade sharp."),
    "tape measure": ("Measure longer distances and dimensions.", "Hook the end securely and read the scale straight on."),
    "steel ruler": ("Measure short lengths and draw straight lines.", "Keep the ruler flat against the work for an accurate mark."),
    "combination square": ("Check 90-degree and 45-degree angles and mark lines.", "Keep the stock firmly against the edge of the workpiece."),
    "spirit level": ("Check whether a surface is level or plumb.", "Center the bubble between the marks for a level reading."),
    "utility knife": ("Score or cut sheet material with a retractable blade.", "Extend only a short blade section and cut away from yourself."),
    "cutter": ("Score or cut sheet material with a retractable blade.", "Extend only a short blade section and cut away from yourself."),
    "file": ("Smooth edges and shape metal or wood by hand.", "Push the file forward with light pressure; use a handle."),
    "rasp": ("Remove material quickly while shaping wood.", "Use controlled strokes and secure the workpiece."),
    "clamp": ("Hold workpieces together while cutting, gluing, or drilling.", "Use pads where needed and apply only enough pressure to hold the work."),
    "drill": ("Make round holes using a rotating drill bit.", "Secure the workpiece, choose the correct bit, and wear eye protection."),
    "grinder": ("Grind, sharpen, or cut material with a rotating abrasive disc.", "Use the guard and face protection; check the disc before use."),
    "circular saw": ("Make straight cuts with a rotating circular blade.", "Set the blade depth and keep both hands clear of the cut line."),
    "jigsaw": ("Cut curves and short straight lines with a reciprocating blade.", "Clamp the work and let the blade reach speed before cutting."),
    "sander": ("Smooth surfaces using an abrasive pad or sheet.", "Move evenly and wear eye and dust protection."),
    "planer": ("Reduce board thickness and flatten wood surfaces.", "Feed wood in the direction of the grain and use push blocks."),
    "router": ("Cut grooves, edges, and profiles in wood.", "Secure the work and move the router against the bit's rotation."),
    "heat gun": ("Apply controlled hot air for shrinking, softening, or drying.", "Keep it moving and away from skin, wiring, and flammable material."),
    "impact driver": ("Drive long screws and fasteners with high rotational force.", "Use impact-rated bits and the correct clutch or speed setting."),
    "bench grinder": ("Sharpen tools or shape metal on a fixed abrasive wheel.", "Stand to the side at startup and keep the tool rest close to the wheel."),
    "workbench": ("Support and secure work while you build or repair.", "Clamp the work securely before cutting, drilling, or filing."),
    "vise": ("Hold a workpiece firmly on a bench.", "Use soft jaws for finished surfaces and do not over-tighten."),
    "drill press": ("Drill accurate, repeatable holes vertically.", "Clamp the workpiece; never hold small stock by hand."),
    "table saw": ("Make straight rip and crosscuts in sheet or board stock.", "Use the blade guard, riving knife, and push stick."),
    "miter saw": ("Make accurate crosscuts and angled cuts.", "Hold the stock firmly against the fence and wait for the blade to stop."),
    "welding": ("Join metal using an arc or wire-feed welding process.", "Use a correctly rated welding helmet, gloves, and ventilation."),
    "helmet": ("Protect the face and eyes from welding arc and sparks.", "Lower the welding visor before striking an arc."),
    "compressor": ("Supply compressed air to pneumatic tools and spray equipment.", "Check the rated pressure and drain tank moisture as instructed."),
    "lathe": ("Shape metal or wood by rotating the workpiece against a cutting tool.", "Secure the work, remove the chuck key, and keep loose clothing away from rotating parts."),
    "spray gun": ("Apply an even coating of paint or finish.", "Use ventilation, respiratory protection, and the correct nozzle."),
    "tool cabinet": ("Store tools in an organized, protected location.", "Return each tool to its labelled drawer or hook."),
    "storage rack": ("Store tools and materials so they are easy to find.", "Place heavy items low and secure tall storage against tipping."),
    "pegboard": ("Hang frequently used tools on labelled hooks.", "Use hooks rated for the tool and keep heavy tools low."),
    "caliper": ("Measure inside, outside, and depth dimensions precisely.", "Clean the jaws, zero the caliper, and avoid excessive measuring force."),
    "multimeter": ("Measure electrical voltage, resistance, and current.", "Select the correct mode and rating; never measure live circuits unless qualified."),
    "marking gauge": ("Scribe a consistent line parallel to a wood edge.", "Set the fence to the required distance and score with the grain."),
    "scriber": ("Scratch a precise layout line on metal.", "Use eye protection and keep the sharp point capped when stored."),
    "center punch": ("Make a small starting dimple for drilling.", "Place the point on the mark and strike carefully with a hammer."),
    "face shield": ("Protect the face from flying chips and splashes.", "Wear safety glasses underneath; a face shield is not a substitute."),
    "goggles": ("Protect the eyes from dust, chips, and splashes.", "Choose impact-rated goggles that fit securely and keep them clean."),
    "gloves": ("Protect hands from abrasion, heat, or sharp edges as rated.", "Choose task-appropriate gloves; do not wear loose gloves near rotating tools."),
    "respirator": ("Filter airborne dust, fumes, or particles when properly fitted.", "Use the correct filter and check the seal before work."),
    "dust masks": ("Reduce exposure to nuisance dust when properly rated.", "Check the rating; a basic mask does not protect against every fume."),
    "ear muffs": ("Reduce exposure to loud workshop noise.", "Wear them snugly over both ears and combine protection when required."),
    "ear plugs": ("Reduce exposure to loud workshop noise.", "Fit them correctly and keep reusable plugs clean."),
    "safety shoes": ("Protect feet from impact, puncture, and workshop hazards.", "Choose safety footwear rated for the hazards in your work area."),
    "first aid": ("Provide basic supplies for minor injuries while help is arranged.", "Know where the kit is and call emergency services for serious injuries."),
    "fire extinguisher": ("Control a small fire only when it is safe to do so.", "Raise the alarm first; use the correct extinguisher and keep an exit behind you."),
    "apron": ("Protect clothing from dirt, sparks, or splashes as rated.", "Choose the right material for the task and secure loose straps."),
    "coveralls": ("Protect clothing and skin from workshop dirt and debris.", "Fasten closures and keep loose fabric away from rotating machinery."),
    "extension cord": ("Supply temporary power to compatible equipment.", "Inspect insulation, use the correct rating, and keep it out of walkways."),
    "power strip": ("Provide multiple outlets for low-load equipment.", "Do not exceed its rating or use it for high-power workshop machines."),
    "work light": ("Illuminate a work area for safer, clearer work.", "Position it to reduce glare and keep cables clear of hazards."),
    "lubricant": ("Reduce friction and protect moving metal parts from corrosion.", "Use the product specified for the machine and wipe up spills."),
    "fastener": ("Join parts using screws, nails, bolts, nuts, or washers.", "Choose the correct type, size, and material for the joint."),
    "adhesive": ("Bond materials using glue, epoxy, or tape.", "Follow cure time and ventilation instructions on the product label."),
    "epoxy": ("Bond or repair surfaces with a two-part adhesive.", "Mix the specified ratio and wear gloves; follow the product safety sheet."),
    "tape": ("Mask, hold, seal, or mark surfaces depending on tape type.", "Use a tape suitable for the surface and temperature."),
}

SAMPLE_CATALOG = [
    ("HT-005", "Ball-peen hammer", "Hand tools", "Shelf A5"),
    ("HT-006", "Rubber mallet", "Hand tools", "Shelf A6"),
    ("HT-007", "Hex key", "Hand tools", "Shelf A7"),
    ("HT-008", "Hand saw", "Hand tools", "Shelf A8"),
    ("HT-009", "Chisel", "Hand tools", "Shelf A9"),
    ("HT-010", "Steel ruler", "Hand tools", "Shelf A10"),
    ("HT-011", "Spirit level", "Hand tools", "Shelf A11"),
    ("HT-012", "Utility knife", "Hand tools", "Shelf A12"),
    ("HT-013", "File", "Hand tools", "Shelf A13"),
    ("HT-014", "C-clamp", "Hand tools", "Shelf A14"),
    ("HT-015", "Hacksaw", "Hand tools", "Shelf A15"),
    ("HT-016", "Coping saw", "Hand tools", "Shelf A16"),
    ("HT-017", "Hand plane", "Hand tools", "Shelf A17"),
    ("HT-018", "Combination square", "Hand tools", "Shelf A18"),
    ("HT-019", "Rasp", "Hand tools", "Shelf A19"),
    ("HT-020", "Bar clamp", "Hand tools", "Shelf A20"),
    ("HT-021", "Phillips screwdriver", "Hand tools", "Shelf A21"),
    ("HT-022", "Long-nose pliers", "Hand tools", "Shelf A22"),
    ("HT-023", "Locking pliers", "Hand tools", "Shelf A23"),
    ("HT-024", "Side cutters", "Hand tools", "Shelf A24"),
    ("HT-025", "Box-end wrench", "Hand tools", "Shelf A25"),
    ("HT-026", "Adjustable wrench", "Hand tools", "Shelf A26"),
    ("HT-027", "Ratchet handle", "Hand tools", "Shelf A27"),
    ("HT-028", "Socket wrench", "Hand tools", "Shelf A28"),
    ("PT-004", "Circular saw", "Power tools", "Cabinet B4"),
    ("PT-005", "Orbital sander", "Power tools", "Cabinet B5"),
    ("PT-006", "Electric planer", "Power tools", "Cabinet B6"),
    ("PT-007", "Woodworking router", "Power tools", "Cabinet B7"),
    ("PT-008", "Heat gun", "Power tools", "Cabinet B8"),
    ("PT-009", "Impact driver", "Power tools", "Cabinet B9"),
    ("PT-010", "Bench grinder", "Power tools", "Cabinet B10"),
    ("SE-001", "Workbench", "Shop equipment", "Workshop bay 1"),
    ("SE-002", "Drill press", "Shop equipment", "Workshop bay 2"),
    ("SE-003", "Table saw", "Shop equipment", "Workshop bay 3"),
    ("SE-004", "Miter saw", "Shop equipment", "Workshop bay 4"),
    ("SE-005", "Arc welding machine", "Shop equipment", "Welding station"),
    ("SE-006", "Welding helmet", "Shop equipment", "Welding station"),
    ("SE-007", "Air compressor", "Shop equipment", "Workshop bay 5"),
    ("SE-008", "Benchtop metal lathe", "Shop equipment", "Machine shop"),
    ("SE-009", "Tool cabinet", "Shop equipment", "Storage wall"),
    ("MS-004", "Vernier caliper", "Measuring & marking", "Drawer C4"),
    ("MS-005", "Marking gauge", "Measuring & marking", "Drawer C5"),
    ("MS-006", "Scriber", "Measuring & marking", "Drawer C6"),
    ("MS-007", "Center punch", "Measuring & marking", "Drawer C7"),
    ("SG-004", "Face shield", "Safety equipment", "Rack D4"),
    ("SG-005", "Welding gloves", "Safety equipment", "Rack D5"),
    ("SG-006", "Dust masks", "Safety equipment", "Rack D6"),
    ("SG-007", "Ear muffs", "Safety equipment", "Rack D7"),
    ("SG-008", "Safety shoes", "Safety equipment", "Rack D8"),
    ("SG-009", "First aid kit", "Safety equipment", "Safety station"),
    ("SG-010", "Fire extinguisher", "Safety equipment", "Safety station"),
    ("SG-011", "Workshop apron", "Safety equipment", "Rack D11"),
    ("SE-028", "Bench vise", "Shop equipment", "Workshop bay 1"),
    ("SE-010", "MIG welding machine", "Shop equipment", "Welding station"),
    ("SE-011", "Spray gun", "Shop equipment", "Workshop bay 5"),
    ("SE-012", "Storage rack", "Shop equipment", "Storage wall"),
    ("SE-013", "Pegboard", "Shop equipment", "Storage wall"),
    ("MS-008", "Pencils", "Measuring & marking", "Drawer C8"),
    ("MS-009", "Chalk line", "Measuring & marking", "Drawer C9"),
    ("SG-012", "Respirator", "Safety equipment", "Rack D12"),
    ("SG-013", "Ear plugs", "Safety equipment", "Rack D13"),
    ("SG-014", "Coveralls", "Safety equipment", "Rack D14"),
    ("SE-014", "Extension cord", "Shop equipment", "Cabinet E3"),
    ("SE-015", "Power strip", "Shop equipment", "Cabinet E3"),
    ("SE-016", "Portable work light", "Shop equipment", "Cabinet E4"),
    ("SE-017", "Penetrating oil", "Shop equipment", "Cabinet E5"),
    ("SE-018", "Machine grease", "Shop equipment", "Cabinet E5"),
    ("SE-019", "Machine oil", "Shop equipment", "Cabinet E5"),
    ("SE-020", "Screws", "Shop equipment", "Parts bin E6"),
    ("SE-021", "Nails", "Shop equipment", "Parts bin E6"),
    ("SE-022", "Bolts", "Shop equipment", "Parts bin E6"),
    ("SE-023", "Nuts", "Shop equipment", "Parts bin E6"),
    ("SE-024", "Washers", "Shop equipment", "Parts bin E6"),
    ("SE-025", "Glue", "Shop equipment", "Parts bin E7"),
    ("SE-026", "Epoxy", "Shop equipment", "Parts bin E7"),
    ("SE-027", "Tape", "Shop equipment", "Parts bin E7"),
]


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS
    ).hex()


def demo_accounts():
    return [
        {
            **user,
            "salt": (salt := secrets.token_bytes(16)).hex(),
            "password_hash": password_hash(DEMO_PASSWORD, salt),
        }
        for user in USERS
    ]


def _tool(tool_id, name, category, condition, location, usage, health, due=None):
    return {
        "id": tool_id,
        "name": name,
        "category": category,
        "condition": condition,
        "location": location,
        "status": "Borrowed" if due else ("Repair" if condition == "Needs repair" else "Available"),
        "usage_count": usage,
        "health": health,
        "maintenance_due": due,
        "photo_url": "",
    }


def remove_tools_without_photos(data):
    tools = [tool for tool in data.get("tools", []) if str(tool.get("photo_url", "")).strip()]
    tool_ids = {tool["id"] for tool in tools}
    data["tools"] = tools
    for key in ("loans", "history", "maintenance"):
        data[key] = [
            entry for entry in data.get(key, [])
            if entry.get("tool_id") in tool_ids
        ]
    return data


def initial_data():
    today = date.today()
    tools = [
        _tool("HT-001", "Claw hammer", "Hand tools", "Good", "Shelf A1", 19, 92),
        _tool("HT-002", "Flathead screwdriver", "Hand tools", "Good", "Shelf A2", 28, 84),
        _tool("HT-003", "Combination pliers", "Hand tools", "Fair", "Shelf A3", 14, 72),
        _tool("HT-004", "Open-end wrench", "Hand tools", "Good", "Shelf A4", 11, 89),
        _tool("PT-001", "Cordless drill", "Power tools", "Good", "Cabinet B1", 35, 78, (today + timedelta(days=2)).isoformat()),
        _tool("PT-002", "Angle grinder", "Power tools", "Good", "Cabinet B2", 23, 86),
        _tool("PT-003", "Jigsaw", "Power tools", "Fair", "Cabinet B3", 16, 69),
        _tool("MS-001", "Digital caliper", "Measuring", "Good", "Drawer C1", 9, 94),
        _tool("MS-002", "Digital multimeter", "Measuring", "Good", "Drawer C2", 21, 88, (today - timedelta(days=1)).isoformat()),
        _tool("MS-003", "Tape measure", "Hand tools", "Good", "Shelf A15", 31, 83),
        _tool("SG-001", "Safety helmet", "Safety gear", "Good", "Rack D1", 12, 96),
        _tool("SG-002", "Work gloves", "Safety gear", "Fair", "Rack D2", 18, 67),
        _tool("SG-003", "Safety goggles", "Safety gear", "Needs repair", "Service bench", 8, 24),
    ]
    for tool_id, name, category, location in SAMPLE_CATALOG:
        tools.append(_tool(tool_id, name, category, "Good", location, 0, 100))
    for tool in tools:
        if tool["category"] == "Measuring":
            tool["category"] = "Measuring & marking"
        elif tool["category"] == "Safety gear":
            tool["category"] = "Safety equipment"
        tool["photo_url"] = ""
    loans = [
        {
            "id": "LN-1001",
            "tool_id": "PT-001",
            "borrower_id": "juan",
            "borrower": "Juan dela Cruz",
            "checkout": (today - timedelta(days=1)).isoformat(),
            "due": (today + timedelta(days=2)).isoformat(),
            "returned": None,
            "note": "Woodworking project",
        },
        {
            "id": "LN-1002",
            "tool_id": "MS-002",
            "borrower_id": "maria",
            "borrower": "Maria Santos",
            "checkout": (today - timedelta(days=4)).isoformat(),
            "due": (today - timedelta(days=1)).isoformat(),
            "returned": None,
            "note": "Electrical bench",
        },
    ]
    history = [
        {
            "id": "EV-1001",
            "tool_id": "HT-001",
            "tool_name": "Claw hammer",
            "borrower": "Pedro Reyes",
            "action": "Returned",
            "date": (today - timedelta(days=1)).isoformat(),
            "due": (today - timedelta(days=1)).isoformat(),
        },
        {
            "id": "EV-1002",
            "tool_id": "PT-001",
            "tool_name": "Cordless drill",
            "borrower": "Juan dela Cruz",
            "action": "Borrowed",
            "date": (today - timedelta(days=1)).isoformat(),
            "due": (today + timedelta(days=2)).isoformat(),
        },
        {
            "id": "EV-1003",
            "tool_id": "MS-002",
            "tool_name": "Digital multimeter",
            "borrower": "Maria Santos",
            "action": "Borrowed",
            "date": (today - timedelta(days=4)).isoformat(),
            "due": (today - timedelta(days=1)).isoformat(),
        },
    ]
    maintenance = [
        {
            "id": "MT-001",
            "tool_id": "PT-003",
            "tool_name": "Jigsaw",
            "task": "Blade alignment and safety check",
            "due": (today + timedelta(days=3)).isoformat(),
            "status": "Scheduled",
        },
        {
            "id": "MT-002",
            "tool_id": "SG-003",
            "tool_name": "Safety goggles",
            "task": "Replace damaged strap",
            "due": today.isoformat(),
            "status": "Needs attention",
        },
    ]
    data = {
        "tools": tools,
        "loans": loans,
        "history": history,
        "maintenance": maintenance,
        "accounts": demo_accounts(),
    }
    return remove_tools_without_photos(data)


def load_data():
    if not DATA_FILE.exists():
        return initial_data()
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        for key in ("tools", "loans", "history", "maintenance"):
            if not isinstance(data.get(key), list):
                raise ValueError(f"Invalid data: {key} must be a list")
        if not isinstance(data.get("accounts"), list) or not data["accounts"]:
            data["accounts"] = demo_accounts()
        seeded = {user["id"]: user for user in USERS}
        for account in data["accounts"]:
            profile = seeded.get(account.get("id"), {})
            for key in ("name", "role", "email", "phone"):
                if key not in account and key in profile:
                    account[key] = profile[key]
        category_aliases = {
            "Measuring": "Measuring & marking",
            "Safety gear": "Safety equipment",
        }
        cleaning_ids = {
            tool.get("id")
            for tool in data["tools"]
            if tool.get("id", "").startswith("CL-")
            or tool.get("category") == "Cleaning & supplies"
        }
        data["tools"] = [
            tool for tool in data["tools"] if tool.get("id") not in cleaning_ids
        ]
        if cleaning_ids:
            for key in ("loans", "history", "maintenance"):
                data[key] = [
                    entry for entry in data[key]
                    if entry.get("tool_id") not in cleaning_ids
                ]
        remove_tools_without_photos(data)

        legacy_names = {
            "HT-002": {"Screwdriver set", "Screwdriver set (flathead and Phillips)"},
            "HT-003": {
                "Pliers set (combination, long-nose, locking, and side cutters)"
            },
            "HT-004": {
                "Wrench set",
                "Wrench set (open-end, box-end, adjustable, sockets, and ratchet)",
            },
            "HT-007": {"Allen / hex key set"},
            "HT-008": {"Hand saw set: hand, hack, and coping saws"},
            "HT-009": {"Chisel and hand plane set"},
            "HT-010": {"Tape measure, steel ruler, and combination square"},
            "HT-012": {"Utility knife / cutter"},
            "HT-013": {"File and rasp set"},
            "HT-014": {"Clamp set: C-clamps and bar clamps"},
            "SE-001": {"Workbench with bench vise"},
            "SE-005": {"Arc / MIG welding machine"},
            "SE-007": {"Air compressor and spray gun"},
            "SE-009": {"Tool cabinet, storage rack, and pegboard"},
            "MS-006": {"Scriber, pencils, and chalk line"},
            "SG-006": {"Dust masks and respirator"},
            "SG-007": {"Ear muffs and ear plugs"},
            "SG-011": {"Workshop apron and coveralls"},
        }
        catalog_names = {
            **{tool_id: name for tool_id, name, _, _ in SAMPLE_CATALOG},
            "HT-002": "Flathead screwdriver",
            "HT-003": "Combination pliers",
            "HT-004": "Open-end wrench",
        }
        existing_ids = {tool.get("id") for tool in data["tools"]}
        for tool in data["tools"]:
            tool["category"] = category_aliases.get(tool.get("category"), tool.get("category"))
            if tool["category"] not in PHOTO_URLS:
                tool["category"] = "Hand tools"
            if tool.get("name") in legacy_names.get(tool.get("id"), set()):
                tool["name"] = catalog_names.get(tool["id"], tool["name"])
            if tool.get("photo_url") in PHOTO_URLS.values():
                tool["photo_url"] = ""
            else:
                tool.setdefault("photo_url", "")
        for tool in data["tools"]:
            if tool["id"] == "MS-003" and tool.get("name") == "Tape measure":
                tool["category"] = "Hand tools"
        return data
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise RuntimeError(f"Could not load {DATA_FILE}: {exc}") from exc


DATA = load_data()
DATA_STORE = None


def configure_data_store(store):
    global DATA, DATA_STORE
    with LOCK:
        DATA_STORE = store
        DATA = store.load()


def save_data():
    if DATA_STORE is not None:
        DATA_STORE.save(DATA)
        return
    temporary = DATA_FILE.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(DATA, indent=2), encoding="utf-8")
    temporary.replace(DATA_FILE)


def person(user_id):
    account = next((entry for entry in DATA["accounts"] if entry["id"] == user_id), None)
    if not account:
        return None
    return {key: account[key] for key in ("id", "name", "role", "email", "phone") if key in account}


def public_users():
    return [person(account["id"]) for account in DATA["accounts"] if person(account["id"])]


def require_user(body):
    user = person(body.get("user_id", ""))
    if not user:
        raise ValueError("Please sign in with a valid account.")
    return user


def require_admin(user):
    if user["role"] != "admin":
        raise PermissionError("Only admins can report damage or manage maintenance.")


def api_state(user_id):
    today = date.today().isoformat()
    with LOCK:
        return {
            **{key: DATA[key] for key in ("tools", "loans", "history", "maintenance")},
            "users": public_users(),
            "current_user": person(user_id),
            "tool_lessons": TOOL_LESSONS,
            "tool_pictures": TOOL_PICTURES,
            "today": today,
            "stats": {
                "total": len(DATA["tools"]),
                "borrowed": sum(tool["status"] == "Borrowed" for tool in DATA["tools"]),
                "overdue": sum(
                    loan["returned"] is None and loan["due"] < today for loan in DATA["loans"]
                ),
                "repair": sum(tool["status"] == "Repair" for tool in DATA["tools"]),
            },
        }


def authenticate(identifier, password):
    identifier = str(identifier).strip()
    password = str(password)
    if not identifier or not password or len(identifier) > 254 or len(password) > 1024:
        return None
    normalized = identifier.lower()
    normalized_phone = "".join(character for character in identifier if character.isdigit())
    account = next(
        (
            entry for entry in DATA["accounts"]
            if normalized == entry.get("email", "").lower()
            or (
                normalized_phone
                and normalized_phone
                == "".join(character for character in entry.get("phone", "") if character.isdigit())
            )
        ),
        None,
    )
    if not account:
        return None
    try:
        salt = bytes.fromhex(account["salt"])
        expected = account["password_hash"]
    except (KeyError, ValueError):
        return None
    if not hmac.compare_digest(password_hash(password, salt), expected):
        return None
    token = secrets.token_urlsafe(32)
    SESSIONS[token] = account["id"]
    return {"token": token, "user": person(account["id"])}


def register_account(body):
    name = str(body.get("name", "")).strip()
    email = str(body.get("email", "")).strip().lower()
    phone = str(body.get("phone", "")).strip()
    password = str(body.get("password", ""))
    confirmation = str(body.get("password_confirmation", ""))
    if not name or len(name) > 80:
        raise ValueError("Enter your name (up to 80 characters).")
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Enter a valid email address.")
    if len(phone) > 32:
        raise ValueError("Enter a valid phone number.")
    phone_digits = "".join(character for character in phone if character.isdigit())
    if phone and not 7 <= len(phone_digits) <= 15:
        raise ValueError("Phone numbers must contain 7 to 15 digits.")
    if len(password) < 8 or len(password) > 1024:
        raise ValueError("Passwords must be at least 8 characters long.")
    if not hmac.compare_digest(password, confirmation):
        raise ValueError("The password and confirmation do not match.")
    for existing in DATA["accounts"]:
        if existing.get("email", "").lower() == email:
            raise ValueError("That email address is already registered.")
        existing_phone = "".join(character for character in existing.get("phone", "") if character.isdigit())
        if phone_digits and existing_phone == phone_digits:
            raise ValueError("That phone number is already registered.")

    account = {
        "id": f"user-{secrets.token_hex(8)}",
        "name": name,
        "email": email,
        "phone": phone,
        "role": "borrower",
        "salt": (salt := secrets.token_bytes(16)).hex(),
        "password_hash": password_hash(password, salt),
    }
    DATA["accounts"].append(account)
    save_data()
    token = secrets.token_urlsafe(32)
    SESSIONS[token] = account["id"]
    return {"token": token, "user": person(account["id"])}


def session_user(handler):
    authorization = handler.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        return None
    return SESSIONS.get(authorization[7:])


def event_id(prefix):
    return f"{prefix}-{int(datetime.now().timestamp() * 1000)}"


def borrow_tool(body):
    user = require_user(body)
    borrower = person(body.get("borrower_id", user["id"]))
    if user["role"] != "admin":
        borrower = user
    if not borrower or borrower["role"] != "borrower":
        raise ValueError("Choose a borrower from the list.")
    tool = next((item for item in DATA["tools"] if item["id"] == body.get("tool_id")), None)
    if not tool:
        raise ValueError("Tool not found.")
    if tool["status"] != "Available":
        raise ValueError(f"{tool['name']} is not available right now.")
    if tool["condition"] in ("Needs repair", "Damaged"):
        raise ValueError("Tools that need repair cannot be borrowed.")
    due = body.get("due", "")
    try:
        due_date = date.fromisoformat(due)
    except (TypeError, ValueError) as exc:
        raise ValueError("Enter a valid due date.") from exc
    if due_date < date.today():
        raise ValueError("The due date cannot be in the past.")

    loan = {
        "id": event_id("LN"),
        "tool_id": tool["id"],
        "borrower_id": borrower["id"],
        "borrower": borrower["name"],
        "checkout": date.today().isoformat(),
        "due": due,
        "returned": None,
        "note": str(body.get("note", ""))[:180],
    }
    tool["status"] = "Borrowed"
    tool["usage_count"] += 1
    tool["health"] = max(10, tool["health"] - 2)
    DATA["loans"].append(loan)
    DATA["history"].append(
        {
            "id": event_id("EV"),
            "tool_id": tool["id"],
            "tool_name": tool["name"],
            "borrower": borrower["name"],
            "action": "Borrowed",
            "date": loan["checkout"],
            "due": due,
        }
    )
    save_data()
    return {"message": f"{tool['name']} checked out to {borrower['name']}!", "loan": loan}


def add_tool(body):
    user = require_user(body)
    require_admin(user)
    tool_id = str(body.get("id", "")).strip().upper()
    name = str(body.get("name", "")).strip()
    category = str(body.get("category", "")).strip()
    condition = str(body.get("condition", "")).strip()
    location = str(body.get("location", "")).strip()
    photo_url = str(body.get("photo_url", "")).strip()
    photo_data = body.get("photo_data", "")
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9./$+% -]{1,31}", tool_id):
        raise ValueError("Enter a 2–32 character ID using letters, numbers, spaces, or Code 39 symbols.")
    if any(tool["id"].casefold() == tool_id.casefold() for tool in DATA["tools"]):
        raise ValueError("That tool ID is already in use.")
    if not name or len(name) > 80:
        raise ValueError("Enter a tool name (up to 80 characters).")
    if category not in PHOTO_URLS:
        raise ValueError("Choose a valid tool category.")
    if condition not in ("Good", "Fair", "Needs repair", "Damaged"):
        raise ValueError("Choose a valid tool condition.")
    if not location or len(location) > 80:
        raise ValueError("Enter a storage location (up to 80 characters).")
    if photo_data:
        photo_url = save_uploaded_photo(photo_data)
    elif photo_url:
        parsed_photo = urlparse(photo_url)
        if (
            len(photo_url) > 1200
            or parsed_photo.scheme != "https"
            or not parsed_photo.netloc
            or parsed_photo.username
            or parsed_photo.password
        ):
            raise ValueError("Enter a valid HTTPS image URL.")
    else:
        photo_url = ""

    health = {"Good": 100, "Fair": 65, "Needs repair": 35, "Damaged": 10}[condition]
    tool = {
        "id": tool_id,
        "name": name,
        "category": category,
        "condition": condition,
        "location": location,
        "status": "Repair" if condition in ("Needs repair", "Damaged") else "Available",
        "usage_count": 0,
        "health": health,
        "maintenance_due": None,
        "photo_url": photo_url,
    }
    DATA["tools"].append(tool)
    save_data()
    return {"message": f"{tool['name']} added to inventory.", "tool": tool}


def save_uploaded_photo(data_url):
    if not isinstance(data_url, str) or len(data_url) > 1_400_000:
        raise ValueError("Choose an image smaller than 1 MB.")
    match = re.fullmatch(r"data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=]+)", data_url)
    if not match:
        raise ValueError("Upload a JPG, PNG, or WebP image.")
    mime, encoded = match.groups()
    try:
        image = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("The uploaded image could not be read.") from exc
    if not image or len(image) > 1_000_000:
        raise ValueError("Choose an image smaller than 1 MB.")
    signatures = {
        "jpeg": (b"\xff\xd8\xff", ".jpg"),
        "png": (b"\x89PNG\r\n\x1a\n", ".png"),
        "webp": (b"RIFF", ".webp"),
    }
    signature, extension = signatures[mime]
    if not image.startswith(signature) or (mime == "webp" and image[8:12] != b"WEBP"):
        raise ValueError("The uploaded file does not match its image format.")
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"tool-{secrets.token_hex(12)}{extension}"
    target = IMAGE_DIR / filename
    temporary = IMAGE_DIR / f".{filename}.tmp"
    temporary.write_bytes(image)
    temporary.replace(target)
    return f"/images/{filename}"


def update_tool_photo(body):
    user = require_user(body)
    require_admin(user)
    tool = next((entry for entry in DATA["tools"] if entry["id"] == body.get("tool_id")), None)
    if not tool:
        raise ValueError("Tool not found.")
    photo_data = body.get("photo_data", "")
    photo_url = str(body.get("photo_url", "")).strip()
    if photo_data:
        tool["photo_url"] = save_uploaded_photo(photo_data)
    elif photo_url:
        parsed_photo = urlparse(photo_url)
        if (
            len(photo_url) > 1200
            or parsed_photo.scheme != "https"
            or not parsed_photo.netloc
            or parsed_photo.username
            or parsed_photo.password
        ):
            raise ValueError("Enter a valid HTTPS image URL.")
        tool["photo_url"] = photo_url
    else:
        raise ValueError("Upload a photo or enter an HTTPS image URL.")
    save_data()
    return {"message": f"Photo updated for {tool['name']}.", "tool": tool}


def return_tool(body):
    user = require_user(body)
    loan = next(
        (
            item
            for item in reversed(DATA["loans"])
            if item["tool_id"] == body.get("tool_id") and item["returned"] is None
        ),
        None,
    )
    if not loan:
        raise ValueError("There is no active loan for this tool.")
    if user["role"] != "admin" and loan["borrower_id"] != user["id"]:
        raise PermissionError("Only the borrower or an admin can return this tool.")
    tool = next(item for item in DATA["tools"] if item["id"] == loan["tool_id"])
    loan["returned"] = date.today().isoformat()
    tool["status"] = "Available" if tool["condition"] not in ("Needs repair", "Damaged") else "Repair"
    DATA["history"].append(
        {
            "id": event_id("EV"),
            "tool_id": tool["id"],
            "tool_name": tool["name"],
            "borrower": loan["borrower"],
            "action": "Returned",
            "date": loan["returned"],
            "due": loan["due"],
        }
    )
    save_data()
    return {"message": f"{tool['name']} returned. Thank you, {loan['borrower']}!"}


def report_damage(body):
    user = require_user(body)
    require_admin(user)
    tool = next((item for item in DATA["tools"] if item["id"] == body.get("tool_id")), None)
    if not tool:
        raise ValueError("Tool not found.")
    tool["condition"] = "Needs repair"
    tool["status"] = "Repair"
    detail = str(body.get("note", "")).strip()[:180]
    DATA["maintenance"].append(
        {
            "id": event_id("MT"),
            "tool_id": tool["id"],
            "tool_name": tool["name"],
            "task": detail or "Inspect and repair reported damage",
            "due": date.today().isoformat(),
            "status": "Needs attention",
        }
    )
    DATA["history"].append(
        {
            "id": event_id("EV"),
            "tool_id": tool["id"],
            "tool_name": tool["name"],
            "borrower": user["name"],
            "action": "Reported damage",
            "date": date.today().isoformat(),
            "due": "",
        }
    )
    save_data()
    return {"message": f"{tool['name']} was flagged for repair."}


def complete_maintenance(body):
    user = require_user(body)
    require_admin(user)
    item = next((entry for entry in DATA["maintenance"] if entry["id"] == body.get("id")), None)
    if not item:
        raise ValueError("Maintenance task not found.")
    item["status"] = "Complete"
    tool = next((entry for entry in DATA["tools"] if entry["id"] == item["tool_id"]), None)
    if tool and tool["status"] == "Repair":
        tool["condition"] = "Good"
        tool["status"] = "Available"
        tool["health"] = max(tool["health"], 75)
    save_data()
    return {"message": f"Maintenance completed for {item['tool_name']}."}


def csv_report():
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Tool", "Tool ID", "Borrower", "Action", "Date", "Due date"])
    with LOCK:
        for row in reversed(DATA["history"]):
            writer.writerow(
                [row["tool_name"], row["tool_id"], row["borrower"], row["action"], row["date"], row["due"]]
            )
    return output.getvalue().encode("utf-8-sig")


def pdf_escape(value):
    return str(value).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def pdf_report():
    with LOCK:
        rows = list(reversed(DATA["history"]))[:35]
    lines = ["TOOLTRACK  |  WORKSHOP ACTIVITY REPORT", f"Generated: {date.today().isoformat()}", ""]
    lines.extend(f"{row['date']}  {row['action']:<16} {row['tool_name']} - {row['borrower']}" for row in rows)
    commands = ["BT", "/F1 10 Tf", "48 790 Td", "14 TL"]
    for index, line in enumerate(lines):
        if index:
            commands.append("T*")
        commands.append(f"({pdf_escape(line[:105])}) Tj")
    commands.append("ET")
    stream = "\n".join(commands).encode("latin-1", errors="replace")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream",
    ]
    document = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(document))
        document.extend(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref_offset = len(document)
    document.extend(f"xref\n0 {len(offsets)}\n".encode())
    document.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        document.extend(f"{offset:010d} 00000 n \n".encode())
    document.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF".encode()
    )
    return bytes(document)


HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#111312">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<title>ToolTrack — Workshop inventory</title>
<style>
:root{color-scheme:dark;--bg:#111312;--panel:#1a1d1b;--panel2:#202421;--line:#303632;--muted:#a2aaa3;--text:#f4f4ed;--accent:#ffad32;--accent2:#f6cb63;--green:#57cf88;--red:#ff7070;--blue:#8ebeff;--shadow:0 12px 32px #0003}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}button,input,select,textarea{font:inherit}button{cursor:pointer}a{color:inherit;text-decoration:none}.shell{min-height:100vh;display:grid;grid-template-columns:252px 1fr}.sidebar{background:#151715;border-right:1px solid var(--line);padding:24px 16px;display:flex;flex-direction:column;gap:26px;position:sticky;top:0;height:100vh}.brand{display:flex;align-items:center;gap:11px;padding:2px 9px}.brand-mark{background:var(--accent);color:#17120a;width:39px;height:39px;border-radius:12px;display:grid;place-items:center;font-size:22px}.brand strong{display:block;font-size:16px;letter-spacing:.02em}.brand small{color:var(--muted);font-size:11px}.section-label{color:#7f8981;font-size:10px;font-weight:800;letter-spacing:.15em;padding:0 11px;margin:0 0 7px}.nav{display:grid;gap:4px}.nav button{display:flex;gap:12px;align-items:center;text-align:left;background:transparent;border:0;border-radius:10px;color:#aab1aa;padding:10px 12px;font-size:13px;font-weight:600}.nav button:hover,.nav button.active{background:#292c28;color:#fff}.nav button.active{box-shadow:inset 3px 0 var(--accent)}.nav .ico{width:20px;text-align:center;font-size:17px}.side-bottom{margin-top:auto}.tip{padding:15px;border:1px solid #554220;border-radius:14px;background:linear-gradient(145deg,#282219,#1a1b18)}.tip b{display:block;color:var(--accent2);font-size:11px;letter-spacing:.1em;margin-bottom:7px}.tip p{margin:0;color:#ddd5c5;font-size:12px}.side-user{margin-top:16px;padding:12px;border-top:1px solid var(--line);display:flex;gap:10px;align-items:center}.avatar{width:34px;height:34px;border-radius:11px;background:#49341b;color:var(--accent2);display:grid;place-items:center;font-weight:800}.side-user strong{display:block;font-size:12px}.side-user small{color:var(--muted);font-size:11px}.main{min-width:0;padding:26px clamp(18px,4vw,48px) 48px;max-width:1600px;width:100%;margin:auto}.topbar{display:flex;align-items:center;justify-content:space-between;gap:20px;margin-bottom:32px}.crumb{color:var(--muted);font-size:12px}.top-actions{display:flex;align-items:center;gap:9px}.icon-btn,.soft-btn{border:1px solid var(--line);background:var(--panel);color:var(--text);border-radius:10px;padding:9px 12px}.icon-btn:hover,.soft-btn:hover{border-color:#666}.page-head{display:flex;justify-content:space-between;align-items:flex-end;gap:20px;margin-bottom:25px}.eyebrow{color:var(--accent);font-size:10px;letter-spacing:.17em;font-weight:900;text-transform:uppercase}.page-head h1{font-size:clamp(25px,3vw,34px);line-height:1.15;letter-spacing:-.04em;margin:5px 0}.page-head p{margin:7px 0 0;color:var(--muted);font-size:13px}.primary{border:0;border-radius:10px;background:var(--accent);color:#1b160d;padding:10px 15px;font-weight:800;transition:transform .15s,filter .15s}.primary:hover{filter:brightness(1.08);transform:translateY(-1px)}.secondary{border:1px solid var(--line);border-radius:10px;background:#232724;color:var(--text);padding:9px 12px;font-weight:700}.secondary:hover{border-color:#707971}.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:13px;margin:22px 0}.stat{padding:17px 18px;background:var(--panel);border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow)}.stat-top{display:flex;justify-content:space-between;color:var(--muted);font-size:12px;font-weight:600}.stat-icon{font-size:18px}.stat-num{font-size:32px;font-weight:850;letter-spacing:-.05em;margin:8px 0 0}.stat-foot{font-size:11px;color:var(--muted)}.good{color:var(--green)}.warn{color:var(--accent2)}.danger{color:var(--red)}.grid-two{display:grid;grid-template-columns:1.35fr 1fr;gap:15px}.panel{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px}.panel-title{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:16px}.panel-title h2{font-size:14px;margin:0}.panel-title span{font-size:11px;color:var(--muted)}.bar-list{display:grid;gap:14px}.bar-row{display:grid;grid-template-columns:125px 1fr 30px;align-items:center;gap:10px;font-size:12px}.track{height:8px;background:#303530;border-radius:12px;overflow:hidden}.fill{height:100%;border-radius:12px;background:linear-gradient(90deg,#e99324,var(--accent2));transition:width .7s ease}.out-list{display:grid;gap:10px}.out-row{display:flex;justify-content:space-between;gap:12px;border-bottom:1px solid #2a2e2a;padding:0 0 10px}.out-row:last-child{border:0;padding:0}.out-row b{font-size:12px}.out-row small{display:block;color:var(--muted);font-size:11px}.out-due{text-align:right;font-size:11px}.feature-row{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:15px}.feature{background:linear-gradient(135deg,#242722,#1a1d1b);border:1px solid var(--line);border-radius:14px;padding:17px}.feature .big{font-size:23px}.feature h3{margin:7px 0 2px;font-size:13px}.feature p{margin:0;color:var(--muted);font-size:11px}.toolbar{display:flex;flex-wrap:wrap;gap:9px;margin-bottom:17px}.input,.select,.textarea{background:#151816;border:1px solid var(--line);border-radius:9px;color:var(--text);padding:10px 12px;outline:none}.input:focus,.select:focus,.textarea:focus{border-color:var(--accent)}.search{flex:1;min-width:210px}.select{min-width:145px}.tool-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:13px}.tool-card{background:var(--panel);border:1px solid var(--line);border-radius:14px;overflow:hidden;transition:transform .18s,border-color .18s}.tool-card:hover{transform:translateY(-2px);border-color:#666}.tool-art{height:132px;background:radial-gradient(ellipse at 50% 110%,#58401f 0,transparent 58%),linear-gradient(135deg,#272a26,#1b1e1b);display:grid;place-items:center;position:relative}.tool-art:after{content:"";position:absolute;inset:auto 0 0;height:1px;background:linear-gradient(90deg,transparent,#634a24,transparent)}.tool-emoji{font-size:58px;filter:drop-shadow(0 10px 9px #0007)}.badge{display:inline-flex;align-items:center;gap:5px;border-radius:30px;padding:4px 8px;font-size:10px;font-weight:750;white-space:nowrap}.badge.available{background:#193627;color:#7fe3a3}.badge.borrowed{background:#43351a;color:#f8cc6f}.badge.overdue{background:#492525;color:#ff9999}.badge.repair{background:#33302b;color:#e5b583}.tool-art .badge{position:absolute;top:10px;right:10px}.tool-info{padding:13px}.tool-name{display:flex;justify-content:space-between;gap:10px}.tool-name h3{margin:0;font-size:14px}.tool-id{font-size:10px;color:var(--muted);font-family:ui-monospace,monospace}.tool-meta{margin-top:9px;display:flex;justify-content:space-between;gap:5px;color:var(--muted);font-size:10px}.barcode{display:block;width:100%;height:33px;margin-top:8px;background:#fff;border-radius:4px;padding:2px}.barcode svg{display:block;width:100%;height:100%}.health{margin-top:12px}.health-head{display:flex;justify-content:space-between;color:var(--muted);font-size:10px;margin-bottom:5px}.health .fill{background:linear-gradient(90deg,#4dbb78,#9cd477)}.health .fill.low{background:linear-gradient(90deg,#d66b50,#eab557)}.card-actions{display:flex;gap:7px;margin-top:12px}.card-actions button{flex:1;padding:7px;font-size:11px}.empty{padding:34px 15px;text-align:center;color:var(--muted);border:1px dashed #464b45;border-radius:13px}.empty strong{display:block;color:var(--text);font-size:14px;margin:7px 0}.table-wrap{overflow:auto}.table{width:100%;border-collapse:collapse;min-width:630px}.table th,.table td{text-align:left;padding:11px 9px;border-bottom:1px solid var(--line);font-size:12px}.table th{color:var(--muted);font-size:10px;letter-spacing:.07em;text-transform:uppercase}.table td small{color:var(--muted)}.form-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.form-field{display:grid;gap:6px}.form-field label{font-size:11px;color:var(--muted);font-weight:700}.form-field.full{grid-column:1/-1}.form-field .input,.form-field .select,.form-field .textarea{width:100%}.textarea{resize:vertical;min-height:80px}.tabs{display:flex;gap:6px;background:#151816;border-radius:10px;padding:4px;margin-bottom:17px;width:max-content}.tabs button{border:0;background:transparent;color:var(--muted);padding:7px 12px;border-radius:7px;font-size:12px}.tabs button.active{background:#33372f;color:white}.maintenance-list{display:grid;gap:11px}.maint-row{display:flex;justify-content:space-between;align-items:center;gap:14px;padding:13px;background:#202320;border:1px solid var(--line);border-radius:11px}.maint-row h3{font-size:13px;margin:0}.maint-row p{font-size:11px;color:var(--muted);margin:3px 0}.maint-row .due{white-space:nowrap;font-size:11px;color:var(--accent2)}.toast{position:fixed;right:23px;bottom:22px;background:#e6f4e8;color:#18251a;border-radius:12px;padding:12px 17px;box-shadow:0 12px 30px #0006;z-index:20;font-weight:750;font-size:13px;animation:slide .22s ease;max-width:min(420px,calc(100vw - 32px))}@keyframes slide{from{transform:translateY(12px);opacity:0}to{transform:translateY(0);opacity:1}}.modal-back{position:fixed;inset:0;background:#0009;display:grid;place-items:center;padding:18px;z-index:10}.modal{width:min(490px,100%);background:var(--panel);border:1px solid #424841;border-radius:16px;padding:22px;box-shadow:var(--shadow)}.modal h2{margin:0 0 5px;font-size:20px}.modal p{margin:0 0 18px;color:var(--muted);font-size:12px}.modal-actions{display:flex;justify-content:flex-end;gap:8px;margin-top:17px}.scanner-options{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}.scanner-status{min-height:18px;margin:9px 0 0;color:var(--muted);font-size:11px}.scanner-status.active{color:var(--accent2)}.scanner-status.success{color:var(--green)}.scanner-status.error{color:var(--red)}.scanner-video{display:none;width:100%;max-height:320px;object-fit:cover;margin-top:10px;border:1px solid var(--line);border-radius:10px;background:#000}.login-screen{position:fixed;inset:0;z-index:30;background:radial-gradient(ellipse at 50% 0,#3a2a12 0,transparent 42%),#111312;display:grid;place-items:center;padding:20px}.login-card{width:min(430px,100%);padding:28px;background:var(--panel);border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow)}.login-card .brand{padding:0 0 18px}.login-card h1{font-size:24px;margin:0 0 5px}.login-card>p{color:var(--muted);font-size:13px;margin:0 0 20px}.login-card .form-field{margin:12px 0}.login-card .primary{width:100%;margin-top:6px}.mobile-menu{display:none}.light{--bg:#f4f4ef;--panel:#fff;--panel2:#f7f7f2;--line:#dedfd6;--muted:#626b63;--text:#1c211d;--shadow:0 8px 22px #2025100d}.light .sidebar{background:#fff}.light .tool-art{background:radial-gradient(ellipse at 50% 110%,#f1d7a8 0,transparent 58%),linear-gradient(135deg,#f1f0e9,#e7e8df)}.light .input,.light .select,.light .textarea,.light .tabs{background:#fff}.light .feature,.light .maint-row{background:#f6f6f0}.light .secondary{background:#f7f7f2;color:#1c211d}.light .empty{border-color:#c3c8bf}
.quiz-photo-viewer{width:min(1000px,100%);height:min(88vh,760px);position:relative;background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:48px 14px 14px}.quiz-photo-viewer img{width:100%;height:100%;object-fit:contain;background:#fff;border-radius:8px}.quiz-photo-viewer button{position:absolute;right:12px;top:10px}
@media(max-width:1100px){.tool-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.grid-two{grid-template-columns:1fr}.feature-row{grid-template-columns:1fr 1fr 1fr}}
@media(max-width:780px){.shell{grid-template-columns:1fr}.sidebar{position:fixed;z-index:15;top:0;left:0;bottom:0;width:270px;transform:translateX(-105%);transition:transform .2s;box-shadow:var(--shadow)}.sidebar.open{transform:translateX(0)}.mobile-menu{display:inline-flex}.main{padding:17px 15px 34px}.topbar{margin-bottom:24px}.stats{grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}.stat{padding:14px}.stat-num{font-size:27px}.feature-row{grid-template-columns:1fr}.page-head{align-items:flex-start}.page-head .primary{font-size:11px;padding:9px}.tool-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}.tool-art{height:105px}.tool-emoji{font-size:47px}.tool-info{padding:10px}.tool-name h3{font-size:12px}.card-actions{gap:5px}.card-actions button{font-size:10px;padding:7px 4px}.bar-row{grid-template-columns:95px 1fr 25px}.top-actions .role-label{display:none}}
@media(max-width:780px){.quiz-layout{grid-template-columns:1fr}.quiz-side{display:grid;grid-template-columns:1fr 1fr;gap:8px}.quiz-side .eyebrow,.quiz-side h3,.quiz-side>p,.quiz-best{grid-column:1/-1}.quiz-badge{border-bottom:0}}
@media(max-width:430px){.tool-grid{grid-template-columns:1fr}.tool-card{display:grid;grid-template-columns:108px 1fr}.tool-art{height:100%;min-height:156px}.tool-emoji{font-size:43px}.tool-info{padding:12px}.page-head h1{font-size:25px}.page-head p{max-width:240px}.form-grid{grid-template-columns:1fr}.form-field.full{grid-column:auto}.top-actions{gap:5px}.icon-btn,.soft-btn{padding:8px}.brand strong{font-size:15px}}
@media(max-width:780px){.quiz-picture{height:260px}}
@media(max-width:430px){.quiz-picture{height:220px}.quiz-photo-viewer{height:82vh;padding:48px 8px 8px}}
.tool-art{overflow:hidden}.tool-photo{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;z-index:0}.tool-art:before{content:"";position:absolute;inset:0;background:linear-gradient(0deg,#111b 0%,transparent 72%);z-index:1}.tool-illustration{position:absolute;inset:0;display:grid;place-items:center;z-index:2;font-size:76px;filter:drop-shadow(0 10px 9px #0007)}.tool-illustration.fallback{display:none}.tool-emoji{position:absolute;left:11px;bottom:8px;z-index:3;font-size:23px;filter:none;background:#171b16d9;border:1px solid #ffffff30;border-radius:9px;padding:2px 6px}.tool-art .badge{z-index:3}.quiz-start{max-width:680px;margin:36px auto;padding:32px;text-align:center}.quiz-start-art{font-size:66px;margin-bottom:8px}.quiz-start h2{font-size:24px;margin:9px 0}.quiz-start>p{color:var(--muted);max-width:470px;margin:0 auto 18px;font-size:13px}.quiz-best{display:flex;justify-content:space-between;align-items:center;padding:12px 14px;margin:18px auto;max-width:340px;border:1px solid var(--line);border-radius:11px;color:var(--muted);font-size:12px}.quiz-best strong{color:var(--accent2)}.quiz-layout{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(210px,.7fr);gap:15px;max-width:1020px;margin:0 auto}.quiz-card{padding:21px}.quiz-top{display:flex;justify-content:space-between;gap:12px;color:var(--muted);font-size:11px;font-weight:750}.quiz-progress{margin:11px 0 17px}.quiz-picture{height:320px;position:relative;display:grid;place-items:center;overflow:hidden;border:1px solid var(--line);border-radius:12px;background:radial-gradient(ellipse at 50% 110%,#58401f 0,transparent 58%),linear-gradient(135deg,#272a26,#1b1e1b)}.quiz-picture .badge{position:absolute;left:10px;top:10px;z-index:2}.quiz-tool-illustration{font-size:clamp(100px,16vw,150px);filter:drop-shadow(0 10px 9px #0007)}.quiz-photo{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#fff}.quiz-image-note{position:absolute;bottom:10px;left:10px;right:10px;padding:7px 10px;border-radius:8px;background:#111d;color:#fff;text-align:center;font-size:11px}.quiz-picture .quiz-image-open{position:absolute;right:10px;top:10px;z-index:3}.quiz-card h2{font-size:19px;margin:17px 0 12px}.quiz-answers{display:grid;grid-template-columns:1fr 1fr;gap:9px}.quiz-answer{display:flex;align-items:center;gap:9px;min-height:54px;padding:9px 12px;background:var(--panel2);border:1px solid var(--line);border-radius:10px;color:var(--text);text-align:left;font-size:12px;font-weight:700}.quiz-answer span{font-size:22px}.quiz-answer:not(:disabled):hover{border-color:var(--accent);transform:translateY(-1px)}.quiz-answer.right{border-color:var(--green);background:#193627}.quiz-answer.wrong{border-color:var(--red);background:#492525}.quiz-feedback{margin-top:14px;padding:14px;border:1px solid var(--line);border-radius:11px;font-size:12px}.quiz-feedback.right{border-color:#326443;background:#172b20}.quiz-feedback.wrong{border-color:#684334;background:#2c211c}.quiz-feedback p{color:var(--muted);margin:8px 0}.quiz-feedback .primary{margin-top:5px}.quiz-side h3{margin:8px 0}.quiz-side>p{font-size:12px;color:var(--muted)}.quiz-badge{display:flex;align-items:center;gap:10px;padding:11px 0;border-bottom:1px solid var(--line);font-size:20px}.quiz-badge b,.quiz-badge small{display:block}.quiz-badge b{font-size:12px}.quiz-badge small{font-size:10px;color:var(--muted)}
</style>
</head>
<body>
<div id="root"></div><div id="toast" hidden></div>
<script>
const categories={
  "Hand tools":{icon:"🔨",label:"Hand tools"},
  "Power tools":{icon:"⚡",label:"Power tools"},
  "Shop equipment":{icon:"🧰",label:"Shop equipment"},
  "Measuring & marking":{icon:"📏",label:"Measuring & marking"},
  "Safety equipment":{icon:"🦺",label:"Safety equipment"}
};
const toolPictures={
  hammer:"🔨",mallet:"🔨",screwdriver:"🪛",pliers:"🗜️",wrench:"🔧",allen:"🗝️","hex key":"🗝️",saw:"🪚",chisel:"🪛","hand plane":"🪵","tape measure":"📏","steel ruler":"📏","combination square":"📐","spirit level":"📐","utility knife":"🔪",cutter:"🔪",file:"🪒",rasp:"🪒",clamp:"🗜️",drill:"🛠️",grinder:"⚙️","circular saw":"🪚",jigsaw:"🪚",sander:"🪵",planer:"🪵",router:"🪛","heat gun":"♨️","impact driver":"⚡",workbench:"🧰",vise:"🗜️",lathe:"⚙️",welding:"🥽",helmet:"⛑️",compressor:"💨","spray gun":"🎨","tool cabinet":"🗄️","storage rack":"🗄️",pegboard:"🧰",caliper:"📏",multimeter:"📟","marking gauge":"📐",scriber:"✏️",pencil:"✏️","chalk line":"📏","center punch":"📍","face shield":"🛡️",gloves:"🧤",respirator:"😷","dust masks":"😷","ear muffs":"🎧","ear plugs":"🎧","safety shoes":"🥾","first aid":"🧰","fire extinguisher":"🧯",apron:"🥼",coveralls:"🥼","extension cord":"🔌","power strip":"🔌","work light":"🔦",lubricant:"🛢️",fastener:"🔩",adhesive:"🧴",epoxy:"🧴",tape:"📏"
};
function pictureFor(tool){
 const name=tool.name.toLowerCase();
 const key=Object.keys(toolPictures).sort((a,b)=>b.length-a.length).find(part=>name.includes(part));
 return key?toolPictures[key]:(categories[tool.category]?.icon||"🔧");
}
const code39={
  "0":"nnnwwnwnn","1":"wnnwnnnnw","2":"nnwwnnnnw","3":"wnwwnnnnn","4":"nnnwwnnnw","5":"wnnwwnnnn","6":"nnwwwnnnn","7":"nnnwnnwnw","8":"wnnwnnwnn","9":"nnwwnnwnn",
  "A":"wnnnnwnnw","B":"nnwnnwnnw","C":"wnwnnwnnn","D":"nnnnwwnnw","E":"wnnnwwnnn","F":"nnwnwwnnn","G":"nnnnnwwnw","H":"wnnnnwwnn","I":"nnwnnwwnn","J":"nnnnwwwnn",
  "K":"wnnnnnnww","L":"nnwnnnnww","M":"wnwnnnnwn","N":"nnnnwnnww","O":"wnnnwnnwn","P":"nnwnwnnwn","Q":"nnnnnnwww","R":"wnnnnnwwn","S":"nnwnnnwwn","T":"nnnnwnwwn",
  "U":"wwnnnnnnw","V":"nwwnnnnnw","W":"wwwnnnnnn","X":"nwnnwnnnw","Y":"wwnnwnnnn","Z":"nwwnwnnnn","-":"nwnnnnwnw",".":"wwnnnnwnn"," ":"nwwnnnwnn","$":"nwnwnwnnn","/":"nwnwnnnwn","+":"nwnnnwnwn","%":"nnnwnwnwn","*":"nwnnwnwnn"
};
function barcodeSvg(value){
  const encoded=`*${value.toUpperCase()}*`;
  if(![...encoded].every(char=>code39[char]))return "";
  let x=4;
  const bars=[];
  for(const char of encoded){
    const pattern=code39[char];
    for(let index=0;index<pattern.length;index++){
      const width=pattern[index]==="w"?3:1;
      if(index%2===0)bars.push(`<rect x="${x}" y="1" width="${width}" height="22"/>`);
      x+=width;
    }
    x+=1;
  }
  const width=x+3;
  return `<span class="barcode" aria-label="Code 39 barcode for ${escapeHTML(value)}"><svg viewBox="0 0 ${width} 30" role="img"><rect width="${width}" height="30" fill="#fff"/>${bars.join("")}<text x="${width/2}" y="29" fill="#111" font-size="5" text-anchor="middle" font-family="monospace">${escapeHTML(value)}</text></svg></span>`;
}
const tips=[
  "Safety first: wear eye protection before using any power tool.",
  "Unplug a tool before changing a blade, bit, or accessory.",
  "Return each tool to its labelled shelf so the next person can find it.",
  "Check cords and guards before use. Report damage straight away.",
  "Keep measuring tools clean and store them in their protective cases."
];
let state=null, currentUser="", token=localStorage.getItem("tooltrack-token")||"", page="dashboard", filterCategory="All", filterStatus="All", searchText="", borrowMode="borrow", loginMode="login", quiz=null, quizBest=Number(localStorage.getItem("tooltrack-quiz-best")||0);
let hardwareBuffer="",hardwareScanTime=0;
const root=document.getElementById("root");
const todayISO=()=>new Date().toISOString().slice(0,10);
const escapeHTML=value=>String(value??"").replace(/[&<>"']/g,char=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
const activeLoans=()=>state.loans.filter(loan=>!loan.returned);
const overdue=loan=>!loan.returned&&loan.due<state.today;
const statusClass=tool=>tool.status==="Repair"?"repair":(tool.status==="Borrowed"?(activeLoans().some(loan=>loan.tool_id===tool.id&&overdue(loan))?"overdue":"borrowed"):"available");
const statusLabel=tool=>({available:"🟢 Available",borrowed:"🟡 Borrowed",overdue:"🔴 Overdue",repair:"🛠️ Repair"}[statusClass(tool)]);
function toast(message){const el=document.getElementById("toast");el.textContent="✅ "+message;el.hidden=false;clearTimeout(window.toastTimer);window.toastTimer=setTimeout(()=>el.hidden=true,3200)}
async function request(path,options={}){
  const headers={"Content-Type":"application/json",...(options.headers||{})};
  if(token)headers.Authorization=`Bearer ${token}`;
  const response=await fetch(path,{...options,headers});
  const type=response.headers.get("content-type")||"";
  if(!response.ok){const payload=type.includes("json")?await response.json():{error:"Request failed"};if(response.status===401&&path!=="/api/login"){token="";currentUser="";state=null;localStorage.removeItem("tooltrack-token");render()}throw new Error(payload.error||"Request failed")}
  return type.includes("json")?response.json():response;
}
async function refresh(){state=await request("/api/state");currentUser=state.current_user.id;render()}
function user(){return state?.users?.find(item=>item.id===currentUser)}
function isAdmin(){return user()?.role==="admin"}
function userLoans(){return activeLoans().filter(loan=>isAdmin()||loan.borrower_id===currentUser)}
function go(next){page=next;document.querySelector(".sidebar")?.classList.remove("open");render()}
function loginScreen(){
  const registering=loginMode==="register";
  const fields=registering
   ?`<div class="form-field"><label for="accountName">FULL NAME</label><input class="input" id="accountName" name="name" autocomplete="name" maxlength="80" required></div><div class="form-field"><label for="accountEmail">EMAIL</label><input class="input" id="accountEmail" name="email" type="email" autocomplete="email" required></div><div class="form-field"><label for="accountPhone">PHONE NUMBER <span style="font-weight:400">(optional)</span></label><input class="input" id="accountPhone" name="phone" type="tel" autocomplete="tel"></div><div class="form-field"><label for="loginPassword">PASSWORD</label><input class="input" id="loginPassword" name="password" type="password" autocomplete="new-password" minlength="8" required></div><div class="form-field"><label for="passwordConfirmation">CONFIRM PASSWORD</label><input class="input" id="passwordConfirmation" name="password_confirmation" type="password" autocomplete="new-password" minlength="8" required></div>`
   :`<div class="form-field"><label for="loginIdentifier">PHONE NUMBER OR EMAIL</label><input class="input" id="loginIdentifier" name="identifier" type="text" autocomplete="username" placeholder="Email or phone number" required></div><div class="form-field"><label for="loginPassword">PASSWORD</label><input class="input" id="loginPassword" name="password" type="password" autocomplete="current-password" placeholder="Enter your password" required></div>`;
  return `<div class="login-screen"><form class="login-card" id="loginForm"><div class="brand"><div class="brand-mark">🔧</div><div><strong>TOOLTRACK</strong><small>Workshop inventory, in control</small></div></div><h1>${registering?"Create your account":"Welcome to the workshop"}</h1><p>${registering?"Register with your own email and password.":"Sign in with your phone number or email and password."}</p>${fields}<p id="loginError" class="danger" role="alert" style="min-height:18px;margin:7px 0"></p><button class="primary" type="submit">${registering?"Create account →":"Sign in →"}</button><button class="secondary" id="authToggle" type="button" style="width:100%;margin-top:10px">${registering?"Already have an account? Sign in":"New here? Create an account"}</button></form></div>`
}
function shell(){
 const links=[["dashboard","▦","Dashboard"],["inventory","🧰","Tools & equipment"],["quiz","🎯","Tool quiz"],["borrow","↗","Borrow / Return"],["history","◷","History"],["maintenance","⚙","Maintenance"],["reports","▤","Reports"],["help","?","About / Help"]];
 return `<div class="shell"><aside class="sidebar"><div class="brand"><div class="brand-mark">🔧</div><div><strong>TOOLTRACK</strong><small>WORKSHOP CONTROL</small></div></div><div><p class="section-label">WORKSPACE</p><nav class="nav">${links.map(([id,icon,label])=>`<button data-page="${id}" class="${page===id?"active":""}"><span class="ico">${icon}</span>${label}${id==="borrow"&&state.stats.overdue?`<span class="badge overdue" style="margin-left:auto">${state.stats.overdue}</span>`:""}</button>`).join("")}</nav></div><div class="side-bottom"><div class="tip"><b>🦺 WORKSHOP TIP</b><p>${tips[new Date().getDate()%tips.length]}</p></div><div class="side-user"><div class="avatar">${escapeHTML((user()?.name||"U").slice(0,1))}</div><div style="min-width:0;flex:1"><strong>${escapeHTML(user()?.name)}</strong><small>${isAdmin()?"Administrator":"Borrower"}</small></div><button class="icon-btn" id="switchUser" title="Switch profile">⇄</button></div></div></aside><main class="main"><header class="topbar"><div style="display:flex;align-items:center;gap:11px"><button class="icon-btn mobile-menu" id="menuButton" aria-label="Open menu">☰</button><span class="crumb">Workshop <span style="color:#5d645e">/</span> ${escapeHTML(pageLabel())}</span></div><div class="top-actions"><span class="role-label" style="font-size:11px;color:var(--muted)">${isAdmin()?"ADMIN VIEW":"BORROWER VIEW"}</span><button class="icon-btn" id="themeButton" title="Toggle light / dark mode">☼</button><button class="soft-btn" id="quickBorrow">＋ Quick borrow</button></div></header><section id="content">${renderPage()}</section></main></div>`
}
function pageLabel(){return ({dashboard:"Dashboard",inventory:"Tools & equipment",quiz:"Tool quiz",borrow:"Borrow / Return",history:"History",maintenance:"Maintenance",reports:"Reports",help:"About / Help"})[page]||"Dashboard"}
function pageHead(title,description,action=""){return `<div class="page-head"><div><div class="eyebrow">Workshop inventory system</div><h1>${title}</h1><p>${description}</p></div>${action}</div>`}
function statCard(label,value,icon,foot,kind=""){
 return `<article class="stat"><div class="stat-top"><span>${label}</span><span class="stat-icon">${icon}</span></div><div class="stat-num ${kind}" data-count="${value}">0</div><div class="stat-foot">${foot}</div></article>`
}
function dashboardPage(){
 const out=activeLoans().filter(loan=>isAdmin()||loan.borrower_id===currentUser);
 const categoryCounts=Object.keys(categories).map(category=>[category,state.tools.filter(tool=>tool.category===category).length]);
 const max=Math.max(...categoryCounts.map(([,count])=>count),1);
 const borrowerCounts={};
 for(const row of state.history)if(row.action==="Returned")borrowerCounts[row.borrower]=(borrowerCounts[row.borrower]||0)+1;
 const leader=Object.entries(borrowerCounts).sort((a,b)=>b[1]-a[1])[0];
 const popular=[...state.tools].sort((a,b)=>b.usage_count-a.usage_count)[0];
 const outTools=out.map(loan=>({loan,tool:state.tools.find(item=>item.id===loan.tool_id)})).filter(item=>item.tool);
 return `${pageHead("Workshop at a glance","Your tools, check-outs, and maintenance — all in one place.",`<button class="primary" data-go="borrow">＋ Check out a tool</button>`)}
 <div class="stats">${statCard("TOTAL TOOLS",state.stats.total,"🧰","Across 6 workshop categories")}${statCard("CURRENTLY OUT",out.length,"↗",`${state.stats.borrowed} checked out workshop-wide`,"warn")}${statCard("OVERDUE",isAdmin()?state.stats.overdue:out.filter(item=>overdue(item)).length,"⏰",state.stats.overdue?"Needs a friendly follow-up":"No overdue tools","danger")}${statCard("NEEDS ATTENTION",state.stats.repair,"🛠️",state.stats.repair?"Keep these off the bench":"Everything looking good","good")}</div>
 ${isAdmin()&&state.stats.overdue?`<div class="panel" style="margin-bottom:15px;border-color:#653535;background:linear-gradient(100deg,#331f1f,#1a1d1b)"><b class="danger">⏰ Overdue alert</b><span style="font-size:12px;color:var(--muted);margin-left:8px">${state.stats.overdue} tool${state.stats.overdue===1?" is":"s are"} past due. Follow up with the borrower below.</span></div>`:""}
 <div class="grid-two"><article class="panel"><div class="panel-title"><h2>Inventory by category</h2><span>${state.tools.length} tools tracked</span></div><div class="bar-list">${categoryCounts.map(([name,count])=>`<div class="bar-row"><span>${categories[name].icon} ${name}</span><div class="track"><div class="fill" style="width:${Math.round(count/max*100)}%"></div></div><b>${count}</b></div>`).join("")}</div></article><article class="panel"><div class="panel-title"><h2>Tools out right now</h2><span>${out.length} active</span></div><div class="out-list">${outTools.length?outTools.map(({loan,tool})=>`<div class="out-row"><div><b>${categories[tool.category]?.icon||"🔧"} ${escapeHTML(tool.name)}</b><small>${escapeHTML(loan.borrower)} · ${tool.id}</small></div><div class="out-due ${overdue(loan)?"danger":"warn"}">${overdue(loan)?"OVERDUE":"Due"}<br>${escapeHTML(loan.due)}</div></div>`).join(""):`<div class="empty" style="padding:17px">No tools are checked out. Everyone returned them on time! 🎉</div>`}</div></article></div>
 <div class="feature-row"><article class="feature"><div class="big">${popular?categories[popular.category].icon:"🔨"}</div><h3>Tool of the week</h3><p>${popular?`${escapeHTML(popular.name)} · ${popular.usage_count} check-outs`:"No check-outs yet"}</p></article><article class="feature"><div class="big">🏅</div><h3>Most responsible borrower</h3><p>${leader?`${escapeHTML(leader[0])} · ${leader[1]} on-time return${leader[1]===1?"":"s"}`:"Leaderboard starts with the first return"}</p></article><article class="feature"><div class="big">🏆</div><h3>Tool master</h3><p>${state.history.filter(row=>row.action==="Returned").length>=5?"Workshop badge unlocked!":"Return 5 tools to unlock the badge"}</p></article></div>`
}
function toolCard(tool){
 const loan=activeLoans().find(item=>item.tool_id===tool.id), overdueNow=loan&&overdue(loan);
 const klass=statusClass(tool),icon=pictureFor(tool);
 const canReturn=loan&&(isAdmin()||loan.borrower_id===currentUser);
 const actions=tool.status==="Available"?`<button class="primary" data-borrow="${tool.id}">Borrow</button>`:tool.status==="Borrowed"?(canReturn?`<button class="secondary" data-return="${tool.id}">Return</button>`:`<button class="secondary" disabled>On loan</button>`):`<button class="secondary" disabled>In repair</button>`;
 const photo=tool.photo_url||"";
 return `<article class="tool-card"><div class="tool-art">${photo?`<img class="tool-photo" src="${escapeHTML(photo)}" alt="${escapeHTML(tool.name)} photo" loading="lazy"><span class="tool-illustration fallback" role="img" aria-label="${escapeHTML(tool.name)}">${icon}</span>`:`<span class="tool-illustration" role="img" aria-label="${escapeHTML(tool.name)}">${icon}</span>`}<span class="tool-emoji" role="img" aria-label="${escapeHTML(tool.category)}">${categories[tool.category]?.icon||"🔧"}</span><span class="badge ${klass}">${statusLabel(tool)}</span></div><div class="tool-info"><div class="tool-name"><h3>${escapeHTML(tool.name)}</h3><span class="tool-id">${escapeHTML(tool.id)}</span></div><div class="tool-meta"><span>${escapeHTML(tool.condition)}</span><span>📍 ${escapeHTML(tool.location)}</span></div>${barcodeSvg(tool.id)}<div class="health"><div class="health-head"><span>Tool health · ${tool.usage_count} uses</span><span>${tool.health}%</span></div><div class="track"><div class="fill ${tool.health<45?"low":""}" style="width:${tool.health}%"></div></div></div><div class="card-actions">${actions}${isAdmin()?`<button class="secondary" data-photo="${tool.id}" title="Add or replace this tool's photo">📷 Photo</button><button class="secondary" data-damage="${tool.id}">⚑ Damage</button>`:""}<button class="secondary" data-label="${tool.id}" title="Copy tool ID">▦ ID</button></div>${loan&&overdueNow?`<div class="tool-meta"><span class="danger">⏰ Due ${escapeHTML(loan.due)} · ${escapeHTML(loan.borrower)}</span></div>`:""}</div></article>`
}
function inventoryPage(){
 const tools=state.tools.filter(tool=>(filterCategory==="All"||tool.category===filterCategory)&&(filterStatus==="All"||statusClass(tool)===filterStatus.toLowerCase())&&(`${tool.name} ${tool.id} ${tool.category} ${tool.location}`.toLowerCase().includes(searchText.toLowerCase())));
 const action=isAdmin()?`<button class="primary" data-add-tool>＋ Add tool</button>`:`<button class="primary" data-go="borrow">＋ Check out</button>`;
 return `${pageHead("Tools & equipment","Search, filter, and manage your workshop inventory.",action)}<div class="toolbar"><input class="input search" id="searchBox" list="toolSuggestions" value="${escapeHTML(searchText)}" placeholder="🔎 Search name, ID, category, location…" autocomplete="off"><datalist id="toolSuggestions">${state.tools.filter(tool=>searchText&&tool.name.toLowerCase().includes(searchText.toLowerCase())).map(tool=>`<option value="${escapeHTML(tool.name)}">${escapeHTML(tool.id)}</option>`).join("")}</datalist><select class="select" id="categoryFilter"><option>All</option>${Object.keys(categories).map(name=>`<option ${filterCategory===name?"selected":""}>${name}</option>`).join("")}</select><select class="select" id="statusFilter"><option value="All">All statuses</option><option value="Available" ${filterStatus==="Available"?"selected":""}>🟢 Available</option><option value="Borrowed" ${filterStatus==="Borrowed"?"selected":""}>🟡 Borrowed</option><option value="Overdue" ${filterStatus==="Overdue"?"selected":""}>🔴 Overdue</option><option value="Repair" ${filterStatus==="Repair"?"selected":""}>🛠️ Repair</option></select><button class="secondary" id="scanButton">▦ Scan barcode</button></div>${tools.length?`<div class="tool-grid">${tools.map(toolCard).join("")}</div>`:`<div class="empty">🔎<strong>No tools match your search.</strong>Try another search or clear the filters.</div>`}`
}
function shuffled(items){
 const result=[...items];
 for(let index=result.length-1;index>0;index--){const swap=Math.floor(Math.random()*(index+1));[result[index],result[swap]]=[result[swap],result[index]]}
 return result;
}
function lessonFor(tool){
 const name=tool.name.toLowerCase();
 const key=Object.keys(state.tool_lessons||{}).sort((a,b)=>b.length-a.length).find(part=>name.includes(part));
 return key?state.tool_lessons[key]:[`Identify this item from ${tool.category}.`,`Look at the tool's shape and label to identify it.`];
}
function startQuiz(){
 const photoTools=shuffled(state.tools.filter(tool=>tool.photo_url));
 const otherTools=shuffled(state.tools.filter(tool=>!tool.photo_url));
 const questions=[...photoTools,...otherTools].slice(0,10).map(tool=>{
  const [use,tip]=lessonFor(tool);
  let alternatives=state.tools.filter(item=>item.id!==tool.id&&item.category===tool.category);
  if(alternatives.length<3)alternatives=state.tools.filter(item=>item.id!==tool.id);
  const choices=shuffled([tool,...shuffled(alternatives).slice(0,3)]);
  return {tool,use,tip,choices,selected:null,correct:null};
 });
 quiz={questions,index:0,score:0,streak:0};
 render();
}
function answerQuiz(toolId){
 if(!quiz)return;
 const question=quiz.questions[quiz.index];
 if(question.selected)return;
 question.selected=toolId;
 question.correct=toolId===question.tool.id;
 if(question.correct){quiz.score+=10;quiz.streak+=1}else{quiz.streak=0}
 quizBest=Math.max(quizBest,quiz.score);
 localStorage.setItem("tooltrack-quiz-best",String(quizBest));
 render();
}
function nextQuizQuestion(){
 if(!quiz)return;
 quiz.index+=1;
 render();
}
function quizPage(){
 const action=`<button class="secondary" data-go="inventory">🧰 Browse tools</button>`;
 if(!quiz)return `${pageHead("Tool ID challenge","Learn to recognize workshop tools and what they do.",action)}<div class="quiz-start panel"><div class="quiz-start-art">🧰🎯</div><div class="eyebrow">10 questions · 10 points each</div><h2>How well do you know your tools?</h2><p>Questions use uploaded tool photos first. If a tool has no photo yet, a clear illustration appears instead. Admins can add exact item photos from the quiz or inventory.</p><div class="quiz-best"><span>🏆 Personal best</span><strong>${quizBest} points</strong></div><button class="primary" data-start-quiz>Start challenge →</button></div>`;
 if(quiz.index>=quiz.questions.length)return `${pageHead("Challenge complete!","Great work—keep practicing to build your tool knowledge.",action)}<div class="quiz-start panel"><div class="quiz-start-art">${quiz.score>=80?"🏆":"🎯"}</div><div class="eyebrow">Your result</div><h2>${quiz.score} / ${quiz.questions.length*10} points</h2><p>${quiz.score>=80?"Excellent workshop knowledge!":quiz.score>=50?"Good work. A little more practice will make you a pro.":"Keep exploring the tools and try again."}</p><div class="quiz-best"><span>🏆 Personal best</span><strong>${quizBest} points</strong></div><button class="primary" data-start-quiz>Play another round →</button></div>`;
 const question=quiz.questions[quiz.index],answered=question.selected!==null;
 const picture=pictureFor(question.tool);
 const image=question.tool.photo_url&&!question.photoFailed?`<img class="quiz-photo" src="${escapeHTML(question.tool.photo_url)}" data-tool-id="${escapeHTML(question.tool.id)}" alt="${escapeHTML(question.tool.name)}"><button class="secondary quiz-image-open" type="button" data-zoom-photo="${escapeHTML(question.tool.photo_url)}" data-zoom-alt="${escapeHTML(question.tool.name)}">⤢ Enlarge</button>`:`<div class="quiz-tool-illustration" role="img" aria-label="${escapeHTML(question.tool.name)} illustration">${picture}</div><span class="quiz-image-note">${question.photoFailed?"Photo could not be loaded — showing an illustration.":"Illustration · no photo uploaded yet"}</span>`;
 const adminPhoto=isAdmin()?`<button class="secondary" data-photo="${escapeHTML(question.tool.id)}">📷 Add exact photo</button>`:"";
 return `${pageHead("Tool ID challenge","Look closely, make your choice, and learn as you play.",action)}<div class="quiz-layout"><article class="panel quiz-card"><div class="quiz-top"><span>QUESTION ${quiz.index+1} OF ${quiz.questions.length}</span><span>⭐ ${quiz.score} points · 🔥 ${quiz.streak} streak</span></div><div class="track quiz-progress"><div class="fill" style="width:${(quiz.index+Number(answered))/quiz.questions.length*100}%"></div></div><div class="quiz-picture">${image}<span class="badge available">${categories[question.tool.category]?.icon||"🔧"} ${escapeHTML(question.tool.category)}</span></div><div style="display:flex;justify-content:flex-end;margin-top:8px">${adminPhoto}</div><h2>Which tool is shown?</h2><div class="quiz-answers">${question.choices.map(choice=>`<button class="quiz-answer ${answered&&choice.id===question.tool.id?"right":""} ${answered&&choice.id===question.selected&&!question.correct?"wrong":""}" data-answer="${escapeHTML(choice.id)}" ${answered?"disabled":""}><span>${pictureFor(choice)}</span>${escapeHTML(choice.name)}</button>`).join("")}</div>${answered?`<div class="quiz-feedback ${question.correct?"right":"wrong"}"><strong>${question.correct?"✅ Correct!":"💡 The correct answer is "+escapeHTML(question.tool.name)+"."}</strong><p><b>What it's for:</b> ${escapeHTML(question.use)}</p><p><b>Safety tip:</b> ${escapeHTML(question.tip)}</p><button class="primary" data-next-quiz>${quiz.index===quiz.questions.length-1?"See results →":"Next question →"}</button></div>`:""}</article><aside class="panel quiz-side"><div class="eyebrow">WORKSHOP LEARNING</div><h3>After your answer</h3><p>You'll get a quick explanation and safety reminder for each tool.</p><div class="quiz-badge">🏅<div><b>Tool spotter</b><small>Earn 50+ points in a round</small></div></div><div class="quiz-badge">🏆<div><b>Workshop expert</b><small>Earn 80+ points in a round</small></div></div><div class="quiz-best"><span>Your best</span><strong>${quizBest}</strong></div></aside></div>`;
}
function showQuizPhoto(src,alt){
 const viewer=document.createElement("div");
 viewer.className="modal-back";
 viewer.innerHTML='<div class="quiz-photo-viewer" role="dialog" aria-modal="true" aria-label="Enlarged tool photo"><button class="secondary" type="button" aria-label="Close enlarged photo">Close ×</button><img></div>';
 const image=viewer.querySelector("img");
 image.src=src;
 image.alt=alt;
 const close=()=>{viewer.remove();document.removeEventListener("keydown",onKey)};
 const onKey=event=>{if(event.key==="Escape")close()};
 viewer.querySelector("button").addEventListener("click",close);
 viewer.addEventListener("click",event=>{if(event.target===viewer)close()});
 document.addEventListener("keydown",onKey);
 document.body.appendChild(viewer);
 viewer.querySelector("button").focus();
}
function borrowPage(){
 const tools=state.tools.filter(tool=>tool.status==="Available"),loans=userLoans();
 return `${pageHead("Borrow & return","Quick check-out and check-in for your workshop.",`<button class="secondary" id="scanButton">▦ Scan tool ID</button>`)}<div class="tabs"><button class="${borrowMode==="borrow"?"active":""}" data-mode="borrow">↗ Borrow</button><button class="${borrowMode==="return"?"active":""}" data-mode="return">↙ Return</button></div>${borrowMode==="borrow"?`<div class="panel" style="max-width:680px"><div class="panel-title"><h2>Check out a tool</h2><span>📅 Due dates keep the workshop moving</span></div><form id="borrowForm" class="form-grid"><div class="form-field full"><label for="toolChoice">TOOL TO BORROW</label><select class="select" id="toolChoice" name="tool_id" required><option value="">Choose an available tool</option>${tools.map(tool=>`<option value="${tool.id}">${categories[tool.category].icon} ${escapeHTML(tool.name)} · ${tool.id}</option>`).join("")}</select>${!tools.length?`<small style="color:var(--muted)">No available tools right now.</small>`:""}</div>${isAdmin()?`<div class="form-field full"><label for="borrowerChoice">BORROWER</label><select class="select" name="borrower_id" id="borrowerChoice" required>${state.users.filter(person=>person.role==="borrower").map(person=>`<option value="${person.id}">${escapeHTML(person.name)}</option>`).join("")}</select></div>`:`<div class="form-field full"><label>BORROWER</label><input class="input" value="${escapeHTML(user().name)}" readonly></div>`}<div class="form-field"><label for="dueDate">DUE DATE</label><input class="input" id="dueDate" name="due" type="date" min="${state.today}" value="${state.today}" required></div><div class="form-field"><label for="borrowNote">PROJECT / NOTE</label><input class="input" id="borrowNote" name="note" maxlength="180" placeholder="Optional"></div><div class="form-field full"><button class="primary" type="submit" ${!tools.length?"disabled":""}>Confirm check-out →</button></div></form></div>`:`<div class="panel"><div class="panel-title"><h2>Active check-outs</h2><span>${loans.length} tool${loans.length===1?"":"s"} currently out ${isAdmin()?"":"to you"}</span></div>${loans.length?`<div class="table-wrap"><table class="table"><thead><tr><th>Tool</th><th>Borrower</th><th>Checked out</th><th>Due</th><th>Status</th><th></th></tr></thead><tbody>${loans.map(loan=>{const tool=state.tools.find(item=>item.id===loan.tool_id);return `<tr><td><b>${escapeHTML(tool?.name||loan.tool_id)}</b><br><small>${escapeHTML(loan.tool_id)}</small></td><td>${escapeHTML(loan.borrower)}</td><td>${escapeHTML(loan.checkout)}</td><td>${escapeHTML(loan.due)}</td><td><span class="badge ${overdue(loan)?"overdue":"borrowed"}">${overdue(loan)?"🔴 Overdue":"🟡 On loan"}</span></td><td><button class="secondary" data-return="${loan.tool_id}">Return</button></td></tr>`}).join("")}</tbody></table></div>`:`<div class="empty">🎉<strong>No overdue tools. Everyone is right on time!</strong>No active check-outs${isAdmin()?"":" for you"}.</div>`}</div>`}`
}
function historyPage(){
 const rows=[...state.history].reverse().filter(row=>isAdmin()||row.borrower===user().name);
 return `${pageHead("Activity history","A clear record of who borrowed each tool, and when it came back.",`<button class="secondary" data-download="csv">↓ Export CSV</button>`)}<div class="panel"><div class="table-wrap"><table class="table"><thead><tr><th>Tool</th><th>Borrower</th><th>Activity</th><th>Date</th><th>Due date</th></tr></thead><tbody>${rows.length?rows.map(row=>`<tr><td><b>${escapeHTML(row.tool_name)}</b><br><small>${escapeHTML(row.tool_id)}</small></td><td>${escapeHTML(row.borrower)}</td><td>${row.action==="Returned"?`<span class="good">↙ Returned</span>`:row.action==="Reported damage"?`<span class="danger">⚑ Damage reported</span>`:`<span class="warn">↗ Borrowed</span>`}</td><td>${escapeHTML(row.date)}</td><td>${escapeHTML(row.due||"—")}</td></tr>`).join(""):`<tr><td colspan="5"><div class="empty">No activity to show yet.</div></td></tr>`}</tbody></table></div></div>`
}
function maintenancePage(){
 const tasks=[...state.maintenance].sort((a,b)=>a.due.localeCompare(b.due));
 return `${pageHead("Maintenance & calibration","Keep tools safe, reliable, and ready for the next job.",isAdmin()?`<button class="primary" id="scanButton">▦ Scan a tool to report</button>`:"")}<div class="stats">${statCard("OPEN TASKS",tasks.filter(item=>item.status!=="Complete").length,"⚙","Scheduled or needs attention","warn")}${statCard("NEEDS ATTENTION",tasks.filter(item=>item.status==="Needs attention").length,"🛠️","Repair before next use","danger")}${statCard("COMPLETED",tasks.filter(item=>item.status==="Complete").length,"✅","Maintenance records")}${statCard("TOOLS TRACKED",state.tools.length,"🧰","Condition and usage recorded")}</div><div class="panel"><div class="panel-title"><h2>Maintenance schedule</h2><span>Repair tools stay unavailable until completed</span></div><div class="maintenance-list">${tasks.length?tasks.map(item=>`<div class="maint-row"><div><h3>${categories[state.tools.find(tool=>tool.id===item.tool_id)?.category]?.icon||"⚙"} ${escapeHTML(item.tool_name)} <span class="tool-id">${escapeHTML(item.tool_id)}</span></h3><p>${escapeHTML(item.task)}</p><span class="badge ${item.status==="Complete"?"available":item.status==="Needs attention"?"repair":"borrowed"}">${item.status==="Complete"?"✅":"⚙"} ${escapeHTML(item.status)}</span></div><div style="display:flex;align-items:center;gap:10px"><span class="due">${escapeHTML(item.due)}</span>${isAdmin()&&item.status!=="Complete"?`<button class="secondary" data-complete="${item.id}">Mark done</button>`:""}</div></div>`).join(""):`<div class="empty">✨<strong>No maintenance tasks.</strong>All tools are ready.</div>`}</div></div>`
}
function reportsPage(){
 const borrowCount=state.history.filter(item=>item.action==="Borrowed").length,returnCount=state.history.filter(item=>item.action==="Returned").length;
 const mostUsed=[...state.tools].sort((a,b)=>b.usage_count-a.usage_count).slice(0,5),max=Math.max(...mostUsed.map(item=>item.usage_count),1);
 return `${pageHead("Reports & insights","Download the workshop log or spot the tools getting the most use.")}<div class="stats">${statCard("CHECK-OUTS",borrowCount,"↗","Recorded borrowing events")}${statCard("RETURNS",returnCount,"↙","Recorded return events")}${statCard("OVERDUE NOW",state.stats.overdue,"⏰","Active loans past due",state.stats.overdue?"danger":"good")}${statCard("REPAIR QUEUE",state.stats.repair,"🛠️","Tools out of circulation","warn")}</div><div class="grid-two"><div class="panel"><div class="panel-title"><h2>Most-used tools</h2><span>Lifetime check-outs</span></div><div class="bar-list">${mostUsed.map(tool=>`<div class="bar-row"><span>${categories[tool.category].icon} ${escapeHTML(tool.name)}</span><div class="track"><div class="fill" style="width:${Math.round(tool.usage_count/max*100)}%"></div></div><b>${tool.usage_count}</b></div>`).join("")}</div></div><div class="panel"><div class="panel-title"><h2>Download report</h2><span>Ready to share or archive</span></div><p style="font-size:12px;color:var(--muted)">Export tool activity, borrower, checkout date, and due date. CSV opens in spreadsheet apps; PDF is a print-ready snapshot.</p><div style="display:flex;gap:9px;flex-wrap:wrap;margin-top:20px"><button class="primary" data-download="csv">↓ Download CSV</button><button class="secondary" data-download="pdf">↓ Download PDF</button></div></div></div>`
}
function helpPage(){
 return `${pageHead("About & help","A simple home for every workshop tool.")}<div class="grid-two"><article class="panel"><div class="panel-title"><h2>How to use ToolTrack</h2><span>Quick guide</span></div><div class="out-list">${[["1","Find a tool","Search by name, category, shelf, or its ID in Tools & equipment."],["2","Check it out","Choose Borrow, select a due date, and confirm the borrower."],["3","Bring it back","Open Borrow / Return → Return and check the tool in."],["4","Learn the tools","Play the Tool ID Challenge to identify tools and learn their uses and safety tips."],["5","Add an exact photo","Admins can upload a photo of the actual item from its inventory card."],["6","Keep records","History shows check-outs and returns. Export CSV or PDF in Reports."]].map(([n,title,desc])=>`<div class="out-row"><div class="avatar">${n}</div><div style="flex:1"><b>${title}</b><small>${desc}</small></div></div>`).join("")}</div></article><article class="panel"><div class="panel-title"><h2>About this demo</h2><span>🔧 ToolTrack</span></div><p style="font-size:13px;color:var(--muted)">A workshop inventory and lending demo with individual tools across five categories.</p><p style="font-size:13px;color:var(--muted)">Create an account with your own email and password, then sign in with your email or phone. Changes persist locally in <code>tooltrack_data.json</code>.</p><div class="panel" style="padding:13px;margin-top:18px"><b style="font-size:12px">Tool photos and barcodes</b><p style="font-size:11px;color:var(--muted);margin:5px 0 0">Cards use tool-specific illustrations until you add an exact photo. Admins can upload a JPG, PNG, or WebP image up to 1 MB. Code 39 barcodes are generated from each tool ID.</p></div><p style="font-size:11px;color:var(--muted);margin-top:16px">Created with Python’s standard library. This demo is served over local HTTP and is not production authentication.</p></article></div>`
}
function renderPage(){
 switch(page){case"inventory":return inventoryPage();case"quiz":return quizPage();case"borrow":return borrowPage();case"history":return historyPage();case"maintenance":return maintenancePage();case"reports":return reportsPage();case"help":return helpPage();default:return dashboardPage()}
}
function animateNumbers(){
 document.querySelectorAll("[data-count]").forEach(node=>{const target=Number(node.dataset.count);let start=0;const step=Math.max(1,Math.ceil(target/16));const timer=setInterval(()=>{start=Math.min(target,start+step);node.textContent=start;if(start>=target)clearInterval(timer)},22)})
}
function render(){
 if(!user()){root.innerHTML=loginScreen();document.getElementById("authToggle").addEventListener("click",()=>{loginMode=loginMode==="login"?"register":"login";render()});document.getElementById("loginForm").addEventListener("submit",async event=>{event.preventDefault();const error=document.getElementById("loginError");const endpoint=loginMode==="register"?"/api/register":"/api/login";try{const result=await request(endpoint,{method:"POST",body:JSON.stringify(Object.fromEntries(new FormData(event.currentTarget)))});token=result.token;localStorage.setItem("tooltrack-token",token);currentUser=result.user.id;await refresh()}catch(loginError){error.textContent=loginError.message;const password=document.getElementById("loginPassword");if(password)password.value=""}});return}
 root.innerHTML=shell();
 document.querySelectorAll(".tool-photo").forEach(image=>image.addEventListener("error",()=>{image.remove();image.parentElement.querySelector(".fallback")?.classList.remove("fallback")},{once:true}));
 document.querySelectorAll(".quiz-photo").forEach(image=>image.addEventListener("error",()=>{const question=quiz?.questions.find(item=>item.tool.id===image.dataset.toolId);if(question)question.photoFailed=true;render()},{once:true}));
 document.querySelectorAll("[data-zoom-photo]").forEach(button=>button.addEventListener("click",()=>showQuizPhoto(button.dataset.zoomPhoto,button.dataset.zoomAlt)));
 document.querySelectorAll("[data-page]").forEach(button=>button.addEventListener("click",()=>go(button.dataset.page)));
 document.querySelectorAll("[data-go]").forEach(button=>button.addEventListener("click",()=>go(button.dataset.go)));
 document.querySelectorAll("[data-mode]").forEach(button=>button.addEventListener("click",()=>{borrowMode=button.dataset.mode;render()}));
 document.querySelectorAll("[data-start-quiz]").forEach(button=>button.addEventListener("click",startQuiz));
 document.querySelectorAll("[data-answer]").forEach(button=>button.addEventListener("click",()=>answerQuiz(button.dataset.answer)));
 document.querySelectorAll("[data-next-quiz]").forEach(button=>button.addEventListener("click",nextQuizQuestion));
 document.getElementById("switchUser").addEventListener("click",async()=>{try{await request("/api/logout",{method:"POST",body:"{}"})}catch(error){toast(error.message)}finally{token="";currentUser="";state=null;localStorage.removeItem("tooltrack-token");render()}});
 document.getElementById("themeButton").addEventListener("click",()=>{document.body.classList.toggle("light");localStorage.setItem("tooltrack-light",document.body.classList.contains("light"))});
 if(localStorage.getItem("tooltrack-light")==="true")document.body.classList.add("light");
 document.getElementById("quickBorrow").addEventListener("click",()=>{borrowMode="borrow";go("borrow")});
 document.getElementById("menuButton").addEventListener("click",()=>document.querySelector(".sidebar").classList.toggle("open"));
 const search=document.getElementById("searchBox");if(search)search.addEventListener("input",event=>{searchText=event.target.value;const cursor=event.target.selectionStart;render();const next=document.getElementById("searchBox");next.focus();next.setSelectionRange(cursor,cursor)});
 const category=document.getElementById("categoryFilter");if(category)category.addEventListener("change",event=>{filterCategory=event.target.value;render()});
 const status=document.getElementById("statusFilter");if(status)status.addEventListener("change",event=>{filterStatus=event.target.value;render()});
 document.querySelectorAll("[data-borrow]").forEach(button=>button.addEventListener("click",()=>{borrowMode="borrow";go("borrow");setTimeout(()=>{const choice=document.getElementById("toolChoice");if(choice)choice.value=button.dataset.borrow},0)}));
 document.querySelectorAll("[data-return]").forEach(button=>button.addEventListener("click",()=>handleAction("/api/return",{tool_id:button.dataset.return,user_id:currentUser})));
 document.querySelectorAll("[data-add-tool]").forEach(button=>button.addEventListener("click",addToolDialog));
 document.querySelectorAll("[data-photo]").forEach(button=>button.addEventListener("click",()=>photoDialog(button.dataset.photo)));
 document.querySelectorAll("[data-damage]").forEach(button=>button.addEventListener("click",()=>damageDialog(button.dataset.damage)));
 document.querySelectorAll("[data-complete]").forEach(button=>button.addEventListener("click",()=>handleAction("/api/maintenance/complete",{id:button.dataset.complete,user_id:currentUser})));
 document.querySelectorAll("[data-download]").forEach(button=>button.addEventListener("click",()=>downloadReport(button.dataset.download)));
 document.querySelectorAll("[data-label]").forEach(button=>button.addEventListener("click",async()=>{try{await navigator.clipboard.writeText(button.dataset.label);toast(`Tool ID ${button.dataset.label} copied`)}catch{toast(`Tool ID: ${button.dataset.label}`)}}));
 document.querySelectorAll("#scanButton").forEach(button=>button.addEventListener("click",scanDialog));
 const form=document.getElementById("borrowForm");if(form)form.addEventListener("submit",async event=>{event.preventDefault();const body=Object.fromEntries(new FormData(form));body.user_id=currentUser;try{const result=await request("/api/borrow",{method:"POST",body:JSON.stringify(body)});toast(result.message);page="dashboard";await refresh()}catch(error){toast(error.message)}});
 animateNumbers();
}
async function handleAction(path,body){try{const result=await request(path,{method:"POST",body:JSON.stringify(body)});toast(result.message);await refresh()}catch(error){toast(error.message)}}
async function downloadReport(format){
 try{
  const response=await request(`/api/report.${format}`);
  const link=document.createElement("a");
  link.href=URL.createObjectURL(await response.blob());
  link.download=`tooltrack-report.${format}`;
  link.click();
  URL.revokeObjectURL(link.href);
 }catch(error){toast(error.message)}
}
function showModal(title,description,content,onSubmit){
 const wrap=document.createElement("div");wrap.className="modal-back";wrap.innerHTML=`<form class="modal"><h2>${title}</h2><p>${description}</p>${content}<div class="modal-actions"><button type="button" class="secondary" data-close>Cancel</button><button type="submit" class="primary">Confirm</button></div></form>`;document.body.appendChild(wrap);wrap.querySelector("[data-close]").onclick=()=>wrap.remove();wrap.addEventListener("click",event=>{if(event.target===wrap)wrap.remove()});wrap.querySelector("form").addEventListener("submit",event=>{event.preventDefault();onSubmit(new FormData(event.currentTarget),wrap)})
}
function damageDialog(toolId){
 const tool=state.tools.find(item=>item.id===toolId);
 showModal("Report tool damage",`Flag ${escapeHTML(tool?.name||toolId)} as unavailable until repaired.`, `<div class="form-field"><label for="damageNote">WHAT NEEDS ATTENTION?</label><textarea class="textarea" name="note" id="damageNote" placeholder="Describe the damage or repair needed"></textarea></div>`,(form,modal)=>{modal.remove();handleAction("/api/damage",{tool_id:toolId,note:form.get("note"),user_id:currentUser})})
}
function readImageFile(file){
 return new Promise((resolve,reject)=>{
  if(!(file instanceof File)||!file.size){resolve("");return}
  if(file.size>1000000){reject(new Error("Choose an image smaller than 1 MB."));return}
  if(!["image/jpeg","image/png","image/webp"].includes(file.type)){reject(new Error("Upload a JPG, PNG, or WebP image."));return}
  const reader=new FileReader();
  reader.onload=()=>resolve(String(reader.result));
  reader.onerror=()=>reject(new Error("The selected image could not be read."));
  reader.readAsDataURL(file);
 })
}
function addToolDialog(){
 const content=`<div class="form-grid"><div class="form-field"><label for="newToolName">TOOL / EQUIPMENT NAME</label><input class="input" id="newToolName" name="name" maxlength="80" required></div><div class="form-field"><label for="newToolId">TOOL ID / SERIAL NUMBER</label><input class="input" id="newToolId" name="id" maxlength="32" pattern="[A-Za-z0-9][A-Za-z0-9./$+% -]{1,31}" required></div><div class="form-field"><label for="newToolCategory">CATEGORY</label><select class="select" id="newToolCategory" name="category" required>${Object.keys(categories).map(category=>`<option value="${category}">${categories[category].icon} ${category}</option>`).join("")}</select></div><div class="form-field"><label for="newToolCondition">CONDITION</label><select class="select" id="newToolCondition" name="condition" required><option>Good</option><option>Fair</option><option>Needs repair</option><option>Damaged</option></select></div><div class="form-field full"><label for="newToolLocation">STORAGE LOCATION</label><input class="input" id="newToolLocation" name="location" maxlength="80" placeholder="e.g. Shelf A2" required></div><div class="form-field full"><label for="newToolFile">UPLOAD A PHOTO <span style="font-weight:400">(JPG, PNG, or WebP; max 1 MB)</span></label><input class="input" id="newToolFile" name="photo_file" type="file" accept="image/jpeg,image/png,image/webp"></div><div class="form-field full"><label for="newToolPhoto">OR PHOTO URL <span style="font-weight:400">(optional; use a clear photo of this exact tool)</span></label><input class="input" id="newToolPhoto" name="photo_url" type="url" placeholder="https://example.com/tool-photo.jpg"></div></div>`;
 showModal("Add a tool or piece of equipment","Add the tool details and, for the most accurate match, upload a photo of the actual item.",content,async(form,modal)=>{try{const body=Object.fromEntries(form);body.photo_data=await readImageFile(form.get("photo_file"));delete body.photo_file;modal.remove();await handleAction("/api/tools",body)}catch(error){toast(error.message)}})
}
function photoDialog(toolId){
 const tool=state.tools.find(item=>item.id===toolId);
 const content=`<div class="form-field"><label for="toolPhotoFile">UPLOAD A PHOTO OF ${escapeHTML(tool?.name||"THIS TOOL")}</label><input class="input" id="toolPhotoFile" name="photo_file" type="file" accept="image/jpeg,image/png,image/webp"></div><div class="form-field" style="margin-top:12px"><label for="toolPhotoUrl">OR USE AN HTTPS PHOTO URL</label><input class="input" id="toolPhotoUrl" name="photo_url" type="url" placeholder="https://example.com/photo.jpg"></div><small style="color:var(--muted)">JPG, PNG, or WebP uploads up to 1 MB. Add a clear image of the exact item.</small>`;
 showModal("Update tool photo",`Replace the photo for ${escapeHTML(tool?.name||toolId)}.`,content,async(form,modal)=>{try{const body={tool_id:toolId,photo_url:form.get("photo_url"),photo_data:await readImageFile(form.get("photo_file"))};modal.remove();await handleAction("/api/tools/photo",body);page="inventory"}catch(error){toast(error.message)}})
}
async function scanDialog(){
 const supported="BarcodeDetector" in window;
 let stream=null,scanLocked=false;
 const scanContent=`<div class="form-field"><label for="scanValue">TOOL ID OR SCANNED VALUE</label><input class="input" name="id" id="scanValue" placeholder="e.g. PT-001" required autofocus autocomplete="off"></div><div class="scanner-options">${supported?`<button type="button" class="secondary" id="cameraScan">📷 Use camera</button><button type="button" class="secondary" id="stopCamera" hidden>Stop camera</button>`:""}<label class="secondary" for="scanImage" style="cursor:pointer">🖼️ Scan image</label><input type="file" id="scanImage" accept="image/*" capture="environment" hidden></div><video id="scanVideo" class="scanner-video" playsinline></video><p id="scannerStatus" class="scanner-status">${supported?"Point the camera at a Code 39 barcode or QR label.":"A physical barcode scanner can type the ID here. Manual entry is always available."}</p>`;
 showModal("Scan a tool", "Use a connected scanner, camera, barcode image, or enter the tool ID manually.",scanContent,(form,modal)=>{
  const value=String(form.get("id")||"").trim().toUpperCase();
  processScannedValue(value,modal);
 });
 const input=document.getElementById("scanValue");
 const status=document.getElementById("scannerStatus");
 const setStatus=(text,kind="")=>{if(status){status.textContent=text;status.className=`scanner-status ${kind}`}};
 function processScannedValue(value,modal=document.querySelector(".modal-back")){
  if(!value||scanLocked)return;
  scanLocked=true;
  const normalized=value.replace(/^TOOL[-:_]?/i,"").trim().toUpperCase();
  const tool=state.tools.find(item=>item.id.toUpperCase()===normalized||item.id.toUpperCase()===value);
  if(stream)stream.getTracks().forEach(track=>track.stop());
  if(!tool){scanLocked=false;setStatus(`Tool ID "${value}" was not found.`, "error");toast("Tool ID not found. Check the label and try again.");return}
  setStatus(`${tool.name} found — ${tool.status}.`, "success");
  if(modal)modal.remove();
  if(tool.status==="Available"){
   borrowMode="borrow";page="borrow";render();
   setTimeout(()=>{const choice=document.getElementById("toolChoice");if(choice)choice.value=tool.id},0);
  }else if(tool.status==="Borrowed"){
   borrowMode="return";page="borrow";render();
  }else{
   toast(`${tool.name} is in repair and cannot be checked out.`);
  }
 }
 if(input){
  input.focus();
  input.addEventListener("paste",()=>setTimeout(()=>{if(input.value.trim().length>=2)setStatus("Scanned or pasted value ready.","active")},0));
 }
 const stopButton=document.getElementById("stopCamera");
 const stopCamera=()=>{
  if(stream)stream.getTracks().forEach(track=>track.stop());
  stream=null;
  const video=document.getElementById("scanVideo");
  if(video){video.pause();video.style.display="none"}
  if(stopButton)stopButton.hidden=true;
 };
 const camera=document.getElementById("cameraScan");
 if(camera)camera.addEventListener("click",async()=>{
  const video=document.getElementById("scanVideo");
  try{
   const detector=new BarcodeDetector({formats:["qr_code","code_128","code_39","ean_13","ean_8"]});
   if(!navigator.mediaDevices?.getUserMedia)throw new Error("Camera unavailable");
   stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:"environment"},audio:false});
   video.srcObject=stream;video.style.display="block";await video.play();
   if(stopButton)stopButton.hidden=false;
   setStatus("Camera active — hold the label inside the frame.","active");
   const poll=async()=>{
    if(!stream||video.paused||video.readyState<2)return;
    try{
     const results=await detector.detect(video);
     if(results.length){
      const value=results[0].rawValue?.trim();
      if(value){input.value=value;processScannedValue(value);return}
     }
    }catch(error){console.error("Barcode scan failed",error)}
    if(stream)requestAnimationFrame(poll);
   };
   poll();
  }catch(error){stopCamera();setStatus("Camera unavailable. Use an uploaded image or connected scanner.","error");toast("Camera unavailable. Use a USB scanner or enter the tool ID.")}
 });
 if(stopButton)stopButton.addEventListener("click",()=>{stopCamera();setStatus("Camera stopped.","")});
 const scanImage=document.getElementById("scanImage");
 if(scanImage)scanImage.addEventListener("change",async()=>{
  if(!scanImage.files?.length)return;
  if(!("BarcodeDetector" in window)){setStatus("Image decoding is not supported in this browser. Use the camera or type the ID.","error");return}
  try{
   setStatus("Decoding barcode image…","active");
   const detector=new BarcodeDetector({formats:["qr_code","code_128","code_39","ean_13","ean_8"]});
   const bitmap=await createImageBitmap(scanImage.files[0]);
   const results=await detector.detect(bitmap);
   bitmap.close();
   if(!results.length){setStatus("No barcode found in the image. Try a clearer photo.","error");return}
   const value=results[0].rawValue?.trim();
   input.value=value||"";
   if(value)processScannedValue(value);
  }catch(error){setStatus("The image could not be decoded. Try another photo or enter the ID.","error")}
 });
}
document.addEventListener("keydown",event=>{
 if(document.querySelector(".modal-back")||["INPUT","TEXTAREA","SELECT"].includes(event.target?.tagName))return;
 const now=Date.now();
 if(event.key==="Enter"){
  if(hardwareBuffer.length>=2){
   const value=hardwareBuffer.trim().toUpperCase();
   const tool=state?.tools.find(item=>item.id.toUpperCase()===value);
   if(tool){
    if(tool.status==="Available"){borrowMode="borrow";page="borrow";render();setTimeout(()=>{const choice=document.getElementById("toolChoice");if(choice)choice.value=tool.id},0)}
    else if(tool.status==="Borrowed"){borrowMode="return";page="borrow";render()}
    else toast(`${tool.name} is in repair and cannot be checked out.`);
   }else toast(`Tool ID "${value}" was not found.`);
  }
  hardwareBuffer="";
  hardwareScanTime=0;
 }else if(event.key.length===1){
  hardwareBuffer=(now-hardwareScanTime>80)?event.key:hardwareBuffer+event.key;
  hardwareScanTime=now;
 }
});
async function start(){
 if(token){
  try{state=await request("/api/state");currentUser=state.current_user.id}
  catch{token="";currentUser="";localStorage.removeItem("tooltrack-token");state=null}
 }
 render();
}
start();
</script>
</body>
</html>"""


class ToolTrackHandler(BaseHTTPRequestHandler):
    server_version = "ToolTrack/1.0"

    def log_message(self, format_string, *args):
        print(f"[{self.log_date_time_string()}] {format_string % args}")

    def send_bytes(self, status, content, content_type, extra_headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, status, payload):
        content = json.dumps(payload).encode("utf-8")
        self.send_bytes(status, content, "application/json; charset=utf-8")

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 1_500_000:
                raise ValueError("Request is too large.")
            if length <= 0:
                raise ValueError("Request body is required.")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("Request body must be an object.")
            return body
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("Invalid JSON request body.") from exc

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            self.send_bytes(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
        elif path == "/favicon.ico":
            self.send_response(302)
            self.send_header("Location", "/favicon.svg")
            self.end_headers()
        elif path == "/favicon.svg":
            icon = (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
                '<rect width="64" height="64" rx="14" fill="#ffad32"/>'
                '<text x="32" y="46" text-anchor="middle" font-size="42">🔧</text>'
                '</svg>'
            )
            self.send_bytes(200, icon.encode("utf-8"), "image/svg+xml")
        elif path == "/api/state":
            with LOCK:
                user_id = session_user(self)
                if not user_id:
                    self.send_json(401, {"error": "Please sign in again."})
                    return
                self.send_json(200, api_state(user_id))
        elif path == "/api/report.csv":
            if not session_user(self):
                self.send_json(401, {"error": "Please sign in again."})
                return
            self.send_bytes(
                200,
                csv_report(),
                "text/csv; charset=utf-8",
                {"Content-Disposition": 'attachment; filename="tooltrack-report.csv"'},
            )
        elif path == "/api/report.pdf":
            if not session_user(self):
                self.send_json(401, {"error": "Please sign in again."})
                return
            self.send_bytes(
                200,
                pdf_report(),
                "application/pdf",
                {"Content-Disposition": 'attachment; filename="tooltrack-report.pdf"'},
            )
        elif path.startswith("/images/"):
            filename = path.removeprefix("/images/")
            if not re.fullmatch(r"tool-[0-9a-f]{24}\.(?:jpg|png|webp)", filename):
                self.send_json(404, {"error": "Image not found."})
                return
            image_path = IMAGE_DIR / filename
            try:
                content = image_path.read_bytes()
            except FileNotFoundError:
                self.send_json(404, {"error": "Image not found."})
                return
            content_type = {
                ".jpg": "image/jpeg",
                ".png": "image/png",
                ".webp": "image/webp",
            }[image_path.suffix]
            self.send_bytes(200, content, content_type)
        else:
            self.send_json(404, {"error": "Not found."})

    def do_POST(self):
        path = urlparse(self.path).path
        if path in ("/api/login", "/api/register"):
            try:
                body = self.read_json()
                with LOCK:
                    if path == "/api/login":
                        result = authenticate(body.get("identifier", ""), body.get("password", ""))
                    else:
                        result = register_account(body)
                if not result:
                    self.send_json(401, {"error": "Invalid phone/email or password."})
                    return
                self.send_json(200, result)
            except ValueError as exc:
                self.send_json(400, {"error": str(exc)})
            except OSError as exc:
                self.send_json(500, {"error": f"Could not save your account: {exc}"})
            return

        if path == "/api/logout":
            with LOCK:
                user_id = session_user(self)
                if not user_id:
                    self.send_json(401, {"error": "Please sign in again."})
                    return
                SESSIONS.pop(self.headers.get("Authorization", "")[7:], None)
            self.send_json(200, {"message": "Signed out."})
            return

        actions = {
            "/api/borrow": borrow_tool,
            "/api/tools": add_tool,
            "/api/tools/photo": update_tool_photo,
            "/api/return": return_tool,
            "/api/damage": report_damage,
            "/api/maintenance/complete": complete_maintenance,
        }
        action = actions.get(path)
        if not action:
            self.send_json(404, {"error": "Not found."})
            return
        with LOCK:
            user_id = session_user(self)
        if not user_id:
            self.send_json(401, {"error": "Please sign in again."})
            return
        try:
            body = self.read_json()
            body["user_id"] = user_id
            with LOCK:
                result = action(body)
            self.send_json(200, result)
        except PermissionError as exc:
            self.send_json(403, {"error": str(exc)})
        except ValueError as exc:
            self.send_json(400, {"error": str(exc)})
        except OSError as exc:
            self.send_json(500, {"error": f"Could not save your change: {exc}"})


def main():
    try:
        server = ThreadingHTTPServer((HOST, PORT), ToolTrackHandler)
    except OSError as exc:
        if exc.errno == EADDRINUSE:
            raise SystemExit(
                f"Port {PORT} is already in use. Try another port, for example: "
                f"PORT={PORT + 1} python app.py"
            ) from None
        raise
    print(f"ToolTrack is running at http://{HOST}:{PORT}")
    print(f"Demo data is stored in {DATA_FILE}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping ToolTrack…")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()