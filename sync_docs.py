"""Local, deterministic documentation sync. No network, model calls or program imports."""
import argparse
import json
import re
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parent
START, END = "<!-- sync:start -->", "<!-- sync:end -->"
DOCS = ("AGENTS.md", "PROJECT.md", "HANDOVER.md", "MIGRATION.md", "DECISIONS.md",
        "README.md", "README.en.md", "CHANGELOG.md")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return path.read_text(encoding="utf-8-sig")


def put(path, text):
    with NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=path.parent,
                            suffix=".docs-tmp", delete=False) as stream:
        stream.write(text)
    Path(stream.name).replace(path)


def section(text, body):
    block = START + "\n" + body.strip() + "\n" + END
    if START not in text and END not in text:
        return text.rstrip() + "\n\n" + block + "\n"
    require(text.count(START) == text.count(END) == 1 and text.index(START)<text.index(END),
            "Broken generated section")
    return text[:text.index(START)] + block + text[text.index(END)+len(END):]


def sync(root=ROOT, check=False):
    root = Path(root)
    mail = (root/"desktop.py").is_file()
    source = read(root/("desktop.py" if mail else "fiberstudio/__init__.py"))
    def literal(name):
        match = re.search(r"^"+name+r"""\s*=\s*['"]([^'"]+)['"]""", source, re.M)
        require(match, "Missing "+name)
        return match[1]
    version = literal("VERSION" if mail else "__version__")
    day = literal("UPDATED_ON" if mail else "__updated__")
    date.fromisoformat(day)
    require(re.fullmatch(r"\d+\.\d+\.\d+",version), "Invalid version")
    docs = {n:read(root/n) for n in DOCS}
    if mail:
        rows = json.loads(read(root/"web/changelog.json"))
        require(rows and (rows[0]["version"],rows[0]["date"])==(version,day), "Version/date mismatch")
        versions = [tuple(map(int,r["version"].split("."))) for r in rows]
        require(versions == sorted(set(versions),reverse=True), "Duplicate or unordered versions")
        for lang,key in [("CHANGELOG.md","changes"),("CHANGELOG.en.md","changes_en")]:
            parts = ["# 更新日志" if lang=="CHANGELOG.md" else "# Release notes"]
            for r in rows:
                date.fromisoformat(r["date"])
                require(r.get(key), "Missing "+key+" for "+r["version"])
                parts.append("## ["+r["version"]+"] - "+r["date"])
                for heading,lines in r[key].items():
                    require(isinstance(lines,list) and lines and all(x.strip() for x in lines), "Empty release notes")
                    parts.extend(["### "+heading,"\n".join("- "+x for x in lines)])
            docs[lang]="\n\n".join(parts)+"\n"
        summary = "\n".join("- "+x for lines in rows[0]["changes"].values() for x in lines)
        files = list(root.glob("*.py")) + list((root/"web").glob("*.js"))
        pending = ""
    else:
        docs["CHANGELOG.en.md"]=read(root/"CHANGELOG.en.md")
        for name in ("CHANGELOG.en.md","CHANGELOG.md"):
            history = docs[name]
            head = re.search(r"^## (\d+\.\d+\.\d+) · (\d{4}-\d\d-\d\d)\s*$",history,re.M)
            require(head and head.groups()==(version,day),name+" needs a matching dated release")
            entry = history[head.end():].split("\n## ",1)[0].strip()
            require(entry, "Empty release notes")
        summary=entry
        pending=history[:head.start()].partition("Unreleased")[2].strip()
        files=list((root/"fiberstudio").rglob("*.py"))+[root/"main.py",root/"tools/publish_release.py"]
    stamp="v"+version+" · "+day
    for name in ("README.md","README.en.md"):
        label = "源码版本" if name=="README.md" else "Source version"
        link = "CHANGELOG.md" if name=="README.md" else "CHANGELOG.en.md"
        docs[name]=section(docs[name],f"**{label} {stamp}** · [Changelog]({link}) · [Migration](MIGRATION.md) · [Handover](HANDOVER.md)")
    docs["HANDOVER.md"]=section(docs["HANDOVER.md"],"## 当前源码 "+stamp+"\n\n"+summary+
                                ("\n\n## 尚未发布\n\n"+pending if pending else ""))
    modules=", ".join("`"+f.relative_to(root).as_posix()+"`" for f in sorted(files))
    docs["PROJECT.md"]=section(docs["PROJECT.md"],"## 源码索引 "+stamp+"\n\n"+modules)
    for name in ("AGENTS.md","MIGRATION.md","DECISIONS.md"):
        docs[name]=section(docs[name],"当前源码 "+stamp+" · [版本变化](CHANGELOG.md) · [交接状态](HANDOVER.md)")
    if (root/"tests").is_dir():
        notes = docs["HANDOVER.md"].partition("## 回归范围 "+version+"\n")[2].split(START)[0]
        refs = re.findall(r"`(tests/[A-Za-z0-9_.-]+)`",notes)
        require(refs and all((root/f).is_file() for f in refs),"Review test references for "+version+" in HANDOVER.md")
        if mail:
            require("Android" in notes,"Document Android impact")
    changed=[]
    for name,body in docs.items():
        require(not re.search(r"(?i)(?:[a-z]:[\\/]users[\\/]|-----BEGIN [A-Z ]*PRIVATE KEY|ya29\.[\w-]{20,}|sk-[\w-]{25,}|[\w.+-]+@gmail\.com\b)",body), "Review private data in "+name)
        p=root/name
        if not p.exists() or read(p)!=body:
            changed.append(name)
    if check:
        require(not changed,"Out of date: "+", ".join(changed))
    else:
        for name in changed:
            put(root/name,docs[name])
    return changed


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    print("Updated:",sync(check=parser.parse_args().check) or "none")
