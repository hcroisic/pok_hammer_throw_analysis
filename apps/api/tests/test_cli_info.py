from pathlib import Path

import pytest

from hammer.__main__ import main


def test_info_affiche_duree_reelle_quand_capture_fps_donnee(
    synthetic_video: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["info", str(synthetic_video), "--capture-fps", "240"])

    out = capsys.readouterr().out
    assert code == 0
    assert "images            : 30" in out
    assert "durée fichier     : 1.000 s" in out
    assert "durée réelle      : 0.125 s" in out


def test_info_n_affiche_pas_duree_reelle_quand_capture_fps_absente(
    synthetic_video: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["info", str(synthetic_video)])

    out = capsys.readouterr().out
    assert code == 0
    assert "durée réelle" not in out


def test_info_retourne_1_quand_fichier_absent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["info", str(tmp_path / "absent.mp4")])

    assert code == 1
    assert "introuvable" in capsys.readouterr().err


def test_info_retourne_1_quand_fichier_illisible(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "pas_une_video.mp4"
    path.write_text("ceci n'est pas une vidéo")

    code = main(["info", str(path)])

    assert code == 1
    assert "erreur" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["0", "-5", "abc", "nan", "inf"])
def test_info_refuse_capture_fps_quand_invalide(synthetic_video: Path, value: str) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["info", str(synthetic_video), "--capture-fps", value])

    assert exc.value.code == 2
