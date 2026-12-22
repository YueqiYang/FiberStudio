from pathlib import Path
import importlib.util
import json
import shutil

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("local_docs", ROOT/"sync_docs.py")
docs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(docs)


def test_sync_clean():
    assert docs.sync(ROOT, check=True) == []


def test_next_release(tmp_path):
    mail = (ROOT/"desktop.py").exists()
    source = "desktop.py" if mail else "fiberstudio/__init__.py"
    for name in (*docs.DOCS, "CHANGELOG.en.md", source):
        p = tmp_path/name
        p.parent.mkdir(exist_ok=True)
        shutil.copyfile(ROOT/name,p)
    src = tmp_path/source
    version="99.1.1"
    day="2099-01-01"
    src.write_text(('VERSION' if mail else '__version__')+' = "'+version+'"\n'+
                   ('UPDATED_ON' if mail else '__updated__')+' = "'+day+'"\n',encoding="utf8")
    if mail:
        (tmp_path/"web").mkdir()
        shutil.copy(ROOT/"web/changelog.json",tmp_path/"web")
    with pytest.raises(ValueError):
        docs.sync(tmp_path)
    if mail:
        p=tmp_path/"web/changelog.json"
        items=json.loads(docs.read(p))
        items.insert(0,dict(version=version,date=day,changes={"新增":["测试"]},changes_en={"Added":["Test"]}))
        p.write_text(json.dumps(items),encoding="utf8")
    else:
        for name in ("CHANGELOG.md","CHANGELOG.en.md"):
            p=tmp_path/name
            p.write_text(docs.read(p).replace("Unreleased","Unreleased\n\n## 99.1.1 · 2099-01-01\n\n- Test",1),encoding="utf8")
    p=tmp_path/"HANDOVER.md"
    p.write_text("manual note\n"+docs.read(p),encoding="utf8")
    with pytest.raises(ValueError,match="Out of date"):
        docs.sync(tmp_path,check=True)
    docs.sync(tmp_path)
    assert docs.read(p).startswith("manual note")
    assert all(version in docs.read(tmp_path/n) for n in docs.DOCS)
    assert docs.sync(tmp_path,check=True)==[]
    (tmp_path/"tests").mkdir()
    with pytest.raises(ValueError,match="test references"):
        docs.sync(tmp_path)
    (tmp_path/"tests").rmdir()
    p.write_text("-----BEGIN "+"PRIVATE KEY-----\n"+docs.read(p),encoding="utf8")
    with pytest.raises(ValueError,match="private data"):
        docs.sync(tmp_path)
