"""T-23：提示詞檔案測試（TC-P-01；design 第 6 節）。

- prompts/spec-interview.prompt.txt 必須與規格書附錄 A 的原文逐字相同。
  只把換行方式（CRLF／LF）統一後比對，其餘任何字元（含空白、全形標點）都不得不同。
- 執行中的系統（app/）不得讀取任何提示詞檔案（design 第 6 節）。
"""

import unittest
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
SPEC_PATH = PROJECT_DIR / "AI-specification.md"
PROMPT_PATH = PROJECT_DIR / "prompts" / "spec-interview.prompt.txt"
APPENDIX_HEADING = "## 附錄 A："


def read_text(path: Path) -> str:
    """以 UTF-8 讀取，並把 CRLF 統一成 LF。"""
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def extract_appendix_a(spec: str) -> str:
    """取出附錄 A 標題之後第一個 ``` 區塊的內容（不含 ``` 兩行）。"""
    lines = spec.split("\n")
    headings = [i for i, line in enumerate(lines) if line.startswith(APPENDIX_HEADING)]
    if len(headings) != 1:
        raise ValueError(f"規格書中「{APPENDIX_HEADING}」應出現 1 次，實際 {len(headings)} 次")
    start = end = None
    for i in range(headings[0] + 1, len(lines)):
        if lines[i].startswith("## "):
            break  # 到下一章了
        if lines[i].strip() == "```":
            if start is None:
                start = i
            else:
                end = i
                break
    if start is None or end is None:
        raise ValueError("附錄 A 中找不到完整的 ``` 區塊")
    return "\n".join(lines[start + 1 : end])


def same_as_appendix(prompt: str, appendix: str) -> bool:
    """檔案結尾允許多一個換行，其餘必須完全相同。"""
    if prompt.endswith("\n"):
        prompt = prompt[:-1]
    return prompt == appendix


class TestSpecInterviewPrompt(unittest.TestCase):
    def test_prompt_file_exists(self):
        self.assertTrue(PROMPT_PATH.is_file())

    def test_prompt_matches_appendix_a_verbatim(self):
        """TC-P-01"""
        appendix = extract_appendix_a(read_text(SPEC_PATH))
        prompt = read_text(PROMPT_PATH)
        self.assertTrue(appendix.strip(), "附錄 A 是空的")
        self.assertTrue(
            same_as_appendix(prompt, appendix),
            "prompts/spec-interview.prompt.txt 與規格書附錄 A 不一致",
        )


class TestComparisonIsStrict(unittest.TestCase):
    """確認比對方式真的會抓到差異，避免測試永遠通過。"""

    APPENDIX = "第一行，有全形逗號。\n第二行"

    def test_identical_passes(self):
        self.assertTrue(same_as_appendix(self.APPENDIX, self.APPENDIX))
        self.assertTrue(same_as_appendix(self.APPENDIX + "\n", self.APPENDIX))

    def test_one_character_changed_fails(self):
        self.assertFalse(same_as_appendix("第一行,有全形逗號。\n第二行", self.APPENDIX))

    def test_extra_space_fails(self):
        self.assertFalse(same_as_appendix("第一行，有全形逗號。 \n第二行", self.APPENDIX))

    def test_missing_line_fails(self):
        self.assertFalse(same_as_appendix("第一行，有全形逗號。", self.APPENDIX))

    def test_extra_blank_lines_at_end_fail(self):
        self.assertFalse(same_as_appendix(self.APPENDIX + "\n\n", self.APPENDIX))

    def test_crlf_is_normalized(self):
        tmp = PROJECT_DIR / "tests" / "_tmp_crlf.txt"
        tmp.write_bytes(self.APPENDIX.replace("\n", "\r\n").encode("utf-8"))
        self.addCleanup(tmp.unlink)
        self.assertTrue(same_as_appendix(read_text(tmp), self.APPENDIX))

    def test_extract_stops_at_appendix_block(self):
        spec = "# 規格\n## 附錄 A：x\n\n```\n甲\n乙\n```\n\n```\n丙\n```\n## 待確認事項\n"
        self.assertEqual(extract_appendix_a(spec), "甲\n乙")

    def test_extract_requires_block(self):
        with self.assertRaises(ValueError):
            extract_appendix_a("## 附錄 A：x\n沒有區塊\n## 下一章\n")


class TestRuntimeDoesNotReadPrompts(unittest.TestCase):
    """design 第 6 節：執行中的系統不讀取任何提示詞。"""

    def test_app_has_no_reference_to_prompts(self):
        offenders = [
            str(p.relative_to(PROJECT_DIR))
            for p in (PROJECT_DIR / "app").rglob("*.py")
            if "prompts" in p.read_text(encoding="utf-8") or ".prompt" in p.read_text(encoding="utf-8")
        ]
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
