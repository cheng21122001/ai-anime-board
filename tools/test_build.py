import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import build  # noqa: E402

TAIBEN = """## 分镜

S01 0:00–0:06 [动] 全景
黄昏，客店门口。

S02 0:06–0:12 [静] 中景
夜，老翁提着灯笼。
老翁：只有这一处……
客人：有个顶就行，不挑。

### 二 吹
"""

XIANZHUANG = """
  S13：11:00 提交，还在生成中。
  S05_豆包1.mp4：客人眼睛瞪大。整条能用。会话 /chat/1。
  S13_豆包1.mp4：第一次，脸变了，不能用。
  S13_豆包1.mp4：补出来了，整条能用。
  S07_豆包1.mp4：女尸俯身吹气。
"""


class ParseTest(unittest.TestCase):
    def test_parse_shots(self):
        shots = build.parse_shots(TAIBEN)
        self.assertEqual([s["id"] for s in shots], ["S01", "S02"])
        self.assertEqual(shots[0]["kind"], "动")
        self.assertEqual(shots[0]["size"], "全景")
        self.assertEqual(shots[0]["desc"], "黄昏，客店门口。")
        self.assertEqual(shots[1]["lines"], ["老翁：只有这一处……", "客人：有个顶就行，不挑。"])

    def test_shot_notes(self):
        n = build.shot_notes(XIANZHUANG)
        self.assertEqual(n["S13"]["verdict"], "能用")
        self.assertIn("补出来了", n["S13"]["note"])
        self.assertEqual(n["S05"]["verdict"], "能用")
        self.assertEqual(n["S07"]["verdict"], "未标注")

    def test_match_files(self):
        self.assertEqual(build.match_files("S1", ["S10.png", "S1.png"]), ["S1.png"])
        self.assertEqual(build.match_files("S06", ["S06.png", "S06_v4.png", "S07.png"]), ["S06_v4.png", "S06.png"])


class BuildTest(unittest.TestCase):
    def test_build_small_film(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            root, out = tmp / "src", tmp / "out"
            film = root / "测试制作"
            (film / "文稿").mkdir(parents=True)
            (film / "关键帧").mkdir()
            (film / "试片").mkdir()
            (film / "文稿" / "分镜台本.md").write_text(TAIBEN)
            (film / "文稿" / "原文.txt").write_text("原文内容")
            (film / "项目现状.md").write_text(XIANZHUANG)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=red:s=320x180", "-frames:v", "1",
                            str(film / "关键帧" / "S01.png")], check=True)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=blue:s=320x180:d=1",
                            str(film / "试片" / "S01_豆包1.mp4")], check=True)
            films = [{"slug": "t", "title": "测试", "dir": "测试制作", "state": "进行中", "source": "x"}]
            data = build.build(root, out, films)
            f = data["films"][0]
            self.assertEqual(f["stages"]["关键帧"], [1, 2])
            self.assertEqual(f["stages"]["视频"], [1, 1])
            self.assertEqual(f["stuck"], "关键帧")
            kf = f["shots"][0]["keyframes"][0]
            self.assertTrue((out / kf).exists())
            vid = f["shots"][0]["videos"][0]
            self.assertTrue((out / vid["url"]).exists())
            self.assertTrue((out / "data" / "films.json").exists())
            self.assertTrue(data["days"])
            m1 = (out / vid["url"]).stat().st_mtime_ns
            build.build(root, out, films)
            self.assertEqual((out / vid["url"]).stat().st_mtime_ns, m1)
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
