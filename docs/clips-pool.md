# 허락받은 클립 풀 사용법

슬롯 2(18:00)는 **허락받은 클립이 3개 이상**이면 그 클립으로 에피소드를 만들고, 아니면 스톡 영상으로 만듭니다.

## 비공개 저장소 구조 (예: `garfield10004-droid/shorts-clips`, 반드시 Private)
```
permissions/tracker.csv      # tools/tracker.py(다른 세션 브랜치)가 만드는 허락 관리표
permissions/proof/*.png      # 허락 DM 캡처
clips/*.mp4                  # 원작자에게 받은 원본
```
다음 조건을 모두 만족한 행만 사용됩니다.
- `status`가 `granted`, 증거 캡처(`proof`)와 파일(`local_file`)이 실제로 존재
- `notes`에 **클립 내용을 한 줄로** 적음 (예: "고양이가 택배상자에 들어감") — 자막이 내용에 맞도록 하기 위함
- `credit_text`에 출처(예: `@mochi_cat`) — 영상 하단과 설명란에 자동 표기

## 연결 (GitHub Secrets)
- `CLIPS_REPO`: `소유자/저장소` (예: `garfield10004-droid/shorts-clips`)
- `CLIPS_REPO_TOKEN`: 그 저장소 **읽기 전용(Contents: Read-only)** 세분화 토큰(Fine-grained PAT)

둘 중 하나라도 없으면 풀은 꺼지고 스톡만 씁니다. 철회 요청이 오면 `tracker.py revoke`로 상태를 바꾸고
그 클립을 쓴 영상을 업로드처에서 내려 주세요.
