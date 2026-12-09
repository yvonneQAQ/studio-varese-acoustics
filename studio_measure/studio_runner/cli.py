from __future__ import annotations

import argparse
import json
import plistlib
import shutil
import sys
from pathlib import Path

import requests

from .rew import StudioREW, MeasurementError
from .workflow import (ROOT, capture, demo, load_config, new_session, now, read_session,
                       refresh_analysis, save_json)
from .report import render_report


def config_path(value):
    path = Path(value)
    if not path.exists():
        if str(value) != "config.local.json":
            raise ValueError(f"找不到配置 {path}")
        shutil.copyfile(ROOT / "config.example.json", path)
        print(f"已创建 {path.resolve()}。可先保留单点 P1，现场补填话放增益、路由和声学条件。")
    return path


def doctor(cfg, output=None):
    info = {"api_url": cfg["api_url"], "connected": False, "installed_rew": [], "notes": []}
    paths = [Path("/Applications/REW/REW.app"), Path("/Applications/REW.app")]
    paths.extend(sorted((ROOT / ".local").glob("rew-api-*/REW.app")))
    for path in paths:
        plist = path / "Contents/Info.plist"
        if plist.exists():
            data = plistlib.loads(plist.read_bytes())
            info["installed_rew"].append({"path": str(path), "bundle_version": data.get("CFBundleShortVersionString")})
    client = StudioREW(cfg["api_url"])
    try:
        info["application_commands"] = client._get("/application/commands")
        info["connected"] = True
        info["snapshot"] = client.snapshot()
        info["measure_commands"] = client._get("/measure/commands")
        info["output_channels"] = client._get("/audio/java/output-channels")
        try:
            client.check_hardware(cfg["hardware"]["device_name_contains"])
            info["hardware_ready"] = True
        except MeasurementError as error:
            info["hardware_ready"] = False
            info["notes"].append(str(error))
        info["notes"].append("未触发扫频；自动扫频仍需 REW Pro。只有实际连接 DM3 才能进行硬件联测。")
    except requests.RequestException as error:
        info["notes"].append(str(error))
        info["notes"].append("需要提供 API 的 REW（rew-iqc 文档要求 5.40 beta＋）。在 Preferences → API 启动服务；没有该页时需更新 REW。")
        info["notes"].append("Pro 授权用于自动触发扫频；支持 API 的免费版可用 --manual，由你在 REW 手动触发扫频。")
    info["calibration"] = cfg["calibration"]
    print(json.dumps(info, ensure_ascii=False, indent=2))
    if output:
        save_json(output, info)
    return 0 if info["connected"] and info.get("hardware_ready") else 2


def menu():
    print("\nStudio measurement · C414 XLS + DM3 + REW / rew-iqc\n"
          "1  检查 REW/API/设备（不播放声音）\n2  生成模拟示例报告（不连接设备）\n"
          "3  开始真实测量 → EQ 建议 → 复测\n4  继续已有会话的 after 复测\n5  重新生成报告\nq  退出")
    choice = input("选择：").strip().lower()
    if choice == "q":
        return []
    if choice == "1":
        return ["doctor"]
    if choice == "2":
        return ["demo"]
    if choice == "3":
        return ["run"]
    if choice in ("4", "5"):
        folder = input("会话目录（可把文件夹拖进终端）：").strip().strip("'\"")
        return ["after" if choice == "4" else "report", "--session", folder]
    raise ValueError("请选择 1–5 或 q。")


def main(argv=None):
    parser = argparse.ArgumentParser(description="C414 XLS + DM3 的 noise / IR / speaker EQ 引导式测量")
    sub = parser.add_subparsers(dest="command")
    init = sub.add_parser("init", help="复制配置模板")
    init.add_argument("--output", default="config.local.json")
    for name in ("doctor", "demo", "before", "run"):
        command = sub.add_parser(name)
        command.add_argument("--config", default="config.local.json")
        if name == "doctor":
            command.add_argument("--output", help="保存只读诊断 JSON")
        else:
            command.add_argument("--output", help="新的会话目录，已有数据不会覆盖")
        if name in ("before", "run"):
            command.add_argument("--manual", action="store_true", help="在 REW 手动触发每次扫频；采集和分析仍自动")
    after = sub.add_parser("after")
    after.add_argument("--session", required=True)
    after.add_argument("--manual", action="store_true")
    after.add_argument("--note", help="实际应用了哪些 EQ / 摆位改动")
    report = sub.add_parser("report")
    report.add_argument("--session", required=True)
    args_list = sys.argv[1:] if argv is None else argv
    try:
        if not args_list:
            if not sys.stdin.isatty():
                parser.print_help()
                return 0
            args_list = menu()
            if not args_list:
                return 0
        args = parser.parse_args(args_list)
        if args.command == "init":
            output = Path(args.output)
            if output.exists():
                raise ValueError(f"{output} 已存在，不覆盖。")
            shutil.copyfile(ROOT / "config.example.json", output)
            print(output.resolve())
            return 0
        if args.command in ("after", "report"):
            path, session = read_session(args.session)
            if args.command == "after":
                note = args.note or input("记录实际 EQ 参数、应用位置和其他改动：").strip()
                if not note:
                    raise ValueError("请记录实际应用的改动，以便解释前后差异。")
                capture(path, session, "after", args.manual, note)
            else:
                refresh_analysis(path, session)
                render_report(path, session)
        else:
            cfg = load_config(config_path(args.config))
            if args.command == "doctor":
                return doctor(cfg, args.output)
            stamp = now(cfg).replace(":", "").replace("-", "")
            folder = args.output or str(Path("runs") / ("demo_" if args.command == "demo" else "live_") / stamp)
            if args.command == "demo":
                path = demo(folder, cfg)
            else:
                path, session = new_session(folder, cfg)
                capture(path, session, "before", args.manual)
                print((path / "eq_suggestions.txt").read_text(encoding="utf-8"))
                print(f"基线报告：{path / 'report.html'}")
                if args.command == "run":
                    note = input("手动应用监听输出 EQ 后输入改动说明，继续复测；输入 q 留待以后：").strip()
                    if note and note.lower() != "q":
                        capture(path, session, "after", args.manual, note)
        print(f"报告：{path / 'report.html'}")
        return 0
    except KeyboardInterrupt:
        print("\n已停止；已完成的测量保留在会话目录。", file=sys.stderr)
        return 130
    except (ValueError, KeyError, OSError, MeasurementError, requests.RequestException) as error:
        print(f"\n未完成：{error}", file=sys.stderr)
        if isinstance(error, requests.HTTPError) and error.response is not None:
            print(error.response.text[:1200], file=sys.stderr)
            if error.response.status_code in (401, 403):
                print("自动扫频需要 REW Pro；可使用 --manual 手动触发。", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
