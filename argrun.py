"""워크플로 입력 문자열을 인자로 나눠 스크립트를 실행한다(코드리뷰 12/6 2차 P2).

사용: ARGS="<문자열>" python argrun.py <script.py>
- 셸 대신 shlex로 나눠 따옴표로 묶은 인자("소재 두 단어")를 지키고, '#' 뒤 메모는 버린다.
- 따옴표가 짝이 안 맞으면 공백 분할로 물러선다(예전 동작과 같음).
"""
import os
import shlex
import subprocess
import sys


def split_args(text: str) -> list[str]:
    try:
        return shlex.split(text or "", comments=True)
    except ValueError:
        return (text or "").split("#", 1)[0].split()


if __name__ == "__main__":
    argv = split_args(os.environ.get("ARGS", ""))
    print("args:", argv)
    sys.exit(subprocess.call([sys.executable, sys.argv[1], *argv]))
