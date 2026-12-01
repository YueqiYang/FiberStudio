from pathlib import Path

import pytest

from fiberstudio.importing import find_matching_files


def test_folder_filters_are_recursive_case_insensitive_and_literal(tmp_path):
    (tmp_path / "sub").mkdir()
    for relative in ("A_tail-1.CSV", "B_tail-1.txt", "C_tail-2.csv", "skip_tail-1.csv", "sub/D_tail-1.csv", "image_tail-1.png"):
        (tmp_path / relative).write_text("placeholder", encoding="utf-8")
    found = find_matching_files(tmp_path, "TAIL,1", ["csv", ".txt"], True, "skip")
    assert {Path(path).name for path in found} == {"A_tail-1.CSV", "B_tail-1.txt", "D_tail-1.csv"}
    assert len(find_matching_files(tmp_path, "tail-1", ["csv"], False, "skip")) == 1


@pytest.mark.parametrize("folder,extensions", [("", ["csv"]), ("missing-folder", ["csv"])])
def test_invalid_folder_rejected(folder, extensions):
    with pytest.raises(ValueError):
        find_matching_files(folder, extensions=extensions)


def test_no_file_type_rejected(tmp_path):
    with pytest.raises(ValueError):
        find_matching_files(tmp_path, extensions=[])
