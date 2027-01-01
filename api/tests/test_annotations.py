"""함수에 적은 자료형의 이름이 모두 그 파일에 있는지 본다.

서버는 파이썬 3.12로 돈다(render.yaml). 3.12는 파일을 읽으면서 자료형의 이름을 찾으므로, 가져오지 않은 이름이 하나만 있어도 서버가 켜지지 않는다.
3.14는 그 이름을 쓸 때에야 찾는다. 그래서 3.14가 깔린 PC에서는 다른 검사가 모두 통과한다.
"""

import importlib
import pkgutil
import sys
import typing
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app


class AnnotationTest(unittest.TestCase):
    def test_every_name_in_an_annotation_is_imported(self):
        checked = 0
        for info in pkgutil.walk_packages(app.__path__, "app."):
            module = importlib.import_module(info.name)
            if "annotations" in vars(module):
                continue  # from __future__ import annotations를 쓴 파일은 이름을 글로만 둔다.
            for name, value in vars(module).items():
                if getattr(value, "__module__", None) != module.__name__ or not callable(value):
                    continue
                members = [item for item in vars(value).values() if callable(item)] if isinstance(value, type) else [value]
                for item in members:
                    if hasattr(item, "__annotate__") or hasattr(item, "__annotations__"):
                        with self.subTest(module=info.name, name=f"{name}.{getattr(item, '__name__', '')}"):
                            typing.get_type_hints(item)
                            checked += 1
        self.assertGreater(checked, 500)


if __name__ == "__main__":
    unittest.main()
