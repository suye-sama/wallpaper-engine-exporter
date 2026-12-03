from wallpaper_exporter.paths import (
    export_folder_for,
    sanitize_windows_name,
    wallpaper_file_stem,
)


def test_sanitize_windows_name_replaces_invalid_characters():
    assert sanitize_windows_name('a:b*c?d"e<f>g|') == "a_b_c_d_e_f_g_"


def test_sanitize_windows_name_handles_empty_values():
    assert sanitize_windows_name("   ") == "untitled"


def test_export_folders_use_only_the_media_group(tmp_path):
    assert export_folder_for(tmp_path) == tmp_path / "导出原图"
    assert export_folder_for(tmp_path, video=True) == tmp_path / "导出视频"


def test_colliding_titles_are_separated_by_workshop_id():
    assert wallpaper_file_stem("A:B", "101") == "A_B [101]"
    assert wallpaper_file_stem("A?B", "202") == "A_B [202]"
