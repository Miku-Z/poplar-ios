#!/usr/bin/env python3
"""Extend the pinned ios-xperia-xz1c geocompat helper for Sony XZ1 poplar.

The lilac helper only admits the 360x640 pt / 720x1280 px / scale 2 native
screen.  G8341 poplar keeps the same 360x640 pt logical geometry but uses
1080x1920 native pixels at scale 3.  This patch accepts both profiles, keeps
the lilac path behaviourally identical, and prints the actual native geometry
in the GLAYOUT diagnostic header instead of the hard-coded lilac values.
"""
import argparse
from pathlib import Path

REPLACEMENTS = [
    (
        "provider native-screen gate",
        "        nativeEligible=fabs(b.size.width-360)<0.01 && fabs(b.size.height-640)<0.01 && fabs(s-2)<0.01 &&\n"
        "                       fabs(n.size.width-720)<0.01 && fabs(n.size.height-1280)<0.01;\n",
        "        nativeEligible=fabs(b.size.width-360)<0.01 && fabs(b.size.height-640)<0.01 &&\n"
        "                       ((fabs(s-2)<0.01 && fabs(n.size.width-720)<0.01 && fabs(n.size.height-1280)<0.01) ||\n"
        "                        (fabs(s-3)<0.01 && fabs(n.size.width-1080)<0.01 && fabs(n.size.height-1920)<0.01));\n",
    ),
    (
        "layout native-screen gate",
        "    return fabs(b.size.width-360)<0.01 && fabs(b.size.height-640)<0.01 && fabs(n.size.width-720)<0.01 && fabs(n.size.height-1280)<0.01 && fabs(s-2)<0.01;\n",
        "    return fabs(b.size.width-360)<0.01 && fabs(b.size.height-640)<0.01 &&\n"
        "        ((fabs(s-2)<0.01 && fabs(n.size.width-720)<0.01 && fabs(n.size.height-1280)<0.01) ||\n"
        "         (fabs(s-3)<0.01 && fabs(n.size.width-1080)<0.01 && fabs(n.size.height-1920)<0.01));\n",
    ),
    (
        "GLAYOUT native geometry header",
        '    char line[190];snprintf(line,sizeof(line),"SWEET GLAYOUT BEGIN rev=4 after_ctor=%u points=360,640 pixels=720,1280 scale=2 grid=%d\\n",after_ctor_seconds,grid_mode);emit(line);\n',
        '    CGRect sb=CGRectZero,nb=CGRectZero;double ss=0;id ms=geo_object((id)objc_lookUpClass("UIScreen"),"mainScreen");\n'
        '    if(!geo_rectangle(ms,"bounds",&sb) || !geo_rectangle(ms,"nativeBounds",&nb) || !geo_method_type(ms,"scale","d")){errno=saved_errno;return result;}\n'
        '    ss=((double (*)(id,SEL))objc_msgSend)(ms,sel_registerName("scale"));\n'
        '    char line[190];snprintf(line,sizeof(line),"SWEET GLAYOUT BEGIN rev=4 after_ctor=%u points=%.0f,%.0f pixels=%.0f,%.0f scale=%.0f grid=%d\\n",after_ctor_seconds,sb.size.width,sb.size.height,nb.size.width,nb.size.height,ss,grid_mode);emit(line);\n',
    ),
]


def patch_file(path: Path) -> None:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise RuntimeError(f"{path}: refusing to patch a UTF-8 BOM file")
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")
    changed = 0

    for label, old, new in REPLACEMENTS:
        count = text.count(old)
        if count == 1:
            text = text.replace(old, new, 1)
            changed += 1
        elif count == 0 and new in text:
            print(f"[SKIP] {label}: already applied")
        elif count == 0:
            raise RuntimeError(f"{path}: expected source for {label!r} not found")
        else:
            raise RuntimeError(f"{path}: {label!r} matched {count} times")

    if changed:
        out = text.replace("\n", "\r\n") if crlf else text
        path.write_bytes(out.encode("utf-8"))
    print(f"[OK] {path}: {changed} hunk(s) applied")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "root",
        nargs="?",
        default=".",
        help="ios-xperia-xz1c checkout root (default: current directory)",
    )
    args = ap.parse_args()
    target = Path(args.root).resolve() / "gpu" / "geocompat" / "geocompat.mm"
    if not target.is_file():
        raise SystemExit(f"missing geocompat source: {target}")
    patch_file(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())