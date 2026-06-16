import pytest
import tempfile
import os
from pathlib import Path
from services.vibe import parse_ai_response, looks_like_path, delete_file


import pytest
import tempfile
import os
import shutil
from pathlib import Path
from services.vibe import parse_ai_response, looks_like_path, delete_file


@pytest.fixture
def tmpdir():
    path = tempfile.mkdtemp()
    yield path
    shutil.rmtree(path, ignore_errors=True)


class TestLooksLikePath:
    def test_file_path_with_slash(self):
        assert looks_like_path("src/main.py") is True
        assert looks_like_path("app/models/user.rb") is True

    def test_file_path_with_dot(self):
        assert looks_like_path("main.py") is True
        assert looks_like_path("Dockerfile.txt") is True

    def test_language_names_are_not_paths(self):
        assert looks_like_path("python") is False
        assert looks_like_path("javascript") is False
        assert looks_like_path("bash") is False
        assert looks_like_path("html") is False
        assert looks_like_path("json") is False
        assert looks_like_path("sql") is False
        assert looks_like_path("go") is False
        assert looks_like_path("rust") is False

    def test_empty_or_plain(self):
        assert looks_like_path("") is False


class TestParseAiResponse:
    def test_creates_file_from_code_block(self, tmpdir):
        response = '''I'll create the file:

```src/main.py
print("hello")
```

Done.'''

        text, files = parse_ai_response(response, tmpdir)

        assert Path(tmpdir, "src/main.py").read_text() == 'print("hello")\n'
        assert "src/main.py" in files
        assert "src/main.py" in text
        assert "src/main.py" in text

    def test_creates_multiple_files(self, tmpdir):
        response = '''Here are your files:

```bot.py
TOKEN = "abc"
```

```config.py
DEBUG = True
```

All done.'''

        text, files = parse_ai_response(response, tmpdir)

        assert Path(tmpdir, "bot.py").read_text() == 'TOKEN = "abc"\n'
        assert Path(tmpdir, "config.py").read_text() == 'DEBUG = True\n'
        assert len(files) == 2
        assert "bot.py" in files
        assert "config.py" in files

    def test_language_block_preserved_as_code(self, tmpdir):
        response = '''Example:

```python
print("hello world")
```

That's it.'''

        text, files = parse_ai_response(response, tmpdir)

        assert files == []
        assert "```python" in text
        assert 'print("hello world")' in text

    def test_mixed_files_and_code_blocks(self, tmpdir):
        response = '''Creating the main file:

```main.py
import utils
```

For reference, here's how to run:

```bash
python main.py
```

And the utility:

```utils.py
def helper():
    pass
```'''

        text, files = parse_ai_response(response, tmpdir)

        assert "main.py" in files
        assert "utils.py" in files
        assert len(files) == 2
        assert "```bash" in text

    def test_text_before_and_after_blocks(self, tmpdir):
        response = '''Let me explain.

```app.py
from flask import Flask
app = Flask(__name__)
```

That creates a Flask app.'''

        text, files = parse_ai_response(response, tmpdir)

        assert "app.py" in files
        assert "Let me explain." in text
        assert "That creates a Flask app." in text

    def test_no_code_blocks_returns_original(self, tmpdir):
        response = "Hello! I can help you with your project."

        text, files = parse_ai_response(response, tmpdir)

        assert files == []
        assert text == response

    def test_empty_response(self, tmpdir):
        text, files = parse_ai_response("", tmpdir)
        assert files == []
        assert text == ""

    def test_delete_block_removes_file(self, tmpdir):
        Path(tmpdir, "legacy.py").write_text("old code")

        response = '''Removing old file:

```DELETE legacy.py
```

Clean now.'''

        text, files = parse_ai_response(response, tmpdir)

        assert not Path(tmpdir, "legacy.py").exists()
        assert "[удалён] legacy.py" in files
        assert "удалён" in text

    def test_delete_nonexistent_file(self, tmpdir):
        response = '''```DELETE missing.py
```'''

        text, files = parse_ai_response(response, tmpdir)

        assert "не удалось удалить" in text.lower()

    def test_delete_without_filename_preserved_as_code(self, tmpdir):
        response = '''```DELETE
some content
```'''

        text, files = parse_ai_response(response, tmpdir)

        assert "```DELETE" in text
        assert len(files) == 0

    def test_leading_slash_stripped_from_path(self, tmpdir):
        response = '''```/usr/local/bin/script.sh
#!/bin/bash
echo hi
```'''

        text, files = parse_ai_response(response, tmpdir)

        assert Path(tmpdir, "usr/local/bin/script.sh").read_text() == '#!/bin/bash\necho hi\n'
        assert "/usr/local/bin/script.sh" in files

    def test_nested_directories_created(self, tmpdir):
        response = '''```a/b/c/d/e/deep.py
x = 42
```'''

        text, files = parse_ai_response(response, tmpdir)

        assert Path(tmpdir, "a/b/c/d/e/deep.py").read_text() == 'x = 42\n'

    def test_file_overwrites_existing(self, tmpdir):
        existing = Path(tmpdir, "config.py")
        existing.write_text("OLD = True")

        response = '''```config.py
NEW = False
```'''

        text, files = parse_ai_response(response, tmpdir)

        assert existing.read_text() == 'NEW = False\n'
        assert "config.py" in files


class TestDeleteFile:
    def test_deletes_file(self, tmpdir):
        Path(tmpdir, "test.txt").write_text("data")
        assert delete_file(tmpdir, "test.txt") is True
        assert not Path(tmpdir, "test.txt").exists()

    def test_deletes_file_in_subdir(self, tmpdir):
        Path(tmpdir, "sub/dir").mkdir(parents=True)
        Path(tmpdir, "sub/dir/test.txt").write_text("data")
        assert delete_file(tmpdir, "sub/dir/test.txt") is True
        assert not Path(tmpdir, "sub/dir/test.txt").exists()

    def test_returns_false_for_missing_file(self, tmpdir):
        assert delete_file(tmpdir, "nonexistent.txt") is False

    def test_path_traversal_prevented(self, tmpdir):
        result = delete_file(tmpdir, "../../../etc/passwd")
        assert result is False
