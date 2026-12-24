"""맥에서 카메라 권한을 요청한다. python -m app.video.camera_permission <장치 번호>

OpenCV는 메인 스레드에서만 권한 창을 띄울 수 있는데, 서버는 카메라를 작업 스레드에서 연다.
그래서 별도 프로세스의 메인 스레드에서 한 번 열어 권한을 먼저 받는다. 화면은 저장하지 않는다.
"""

import sys

import cv2


def main() -> int:
    capture = cv2.VideoCapture(int(sys.argv[1]))
    opened = capture.isOpened()
    capture.release()
    return 0 if opened else 1


if __name__ == "__main__":
    raise SystemExit(main())
