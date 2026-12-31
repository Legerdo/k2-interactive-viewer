# K2 소총 인터랙티브 뷰어

대한민국 K2 소총의 3D 모델을 브라우저에서 돌려 보고, 분해·결합하고, 작동시켜 볼 수 있는 웹 뷰어입니다.

**바로 열기: https://legerdo.github.io/k2-interactive-viewer/**

![둘러보기 화면](images/explore.jpg)

![내부 투시와 1/20 슬로모션](images/slow-motion.jpg)

## 기능

| 탭 | 내용 |
|---|---|
| 둘러보기 | 부품 이름과 역할, 부품 펼치기, 내부 투시, 개머리판 접기 |
| 분해·결합 | 사용설명서 순서의 16단계, 자동 재생, 부품을 직접 눌러 분해·결합 |
| 작동·발사 | 안전·단발·점사·연발, 탄피 분출, 30발 소진 후 노리쇠 후퇴 고정, 슬로모션 |

## 범위

외형과 야전 분해 수준의 부품만 만든 감상용 모델입니다. 외형은 측면 사진을 따라 그렸고 폭과 내부 부품 치수는 추정값입니다. 격발기구 내부는 없으며, 실제 총기의 정비나 제작 자료로 쓸 수 없습니다. 발사 타이밍과 탄피 움직임은 근사값입니다.

## 만든 방법

형상은 [Sculta](https://github.com/wrong-nebula/sculta) 0.6.0 스크립트로 모델링했고, Blender 5.2에서 모서리를 다듬어 three.js 뷰어에 넣었습니다.

| 경로 | 내용 |
|---|---|
| `docs/index.html` | 배포되는 뷰어 (모델까지 담긴 파일 하나) |
| `*.sculta` | 모델 원본 |
| `export_web.py`, `anim.py`, `k2scene.py` | 웹용 모델과 분해 타임라인 내보내기 |
| `web/` | 뷰어 소스 |
| `renders/` | Blender 정지 렌더 (분해용 내부 부품을 넣기 전 모델) |

다시 빌드하기:

```powershell
python gen_markings.py   # fontTools, 나눔고딕 필요
npx -y sculta-3d@0.6.0 eval --unit mm --scene --out out/k2.glb k2.sculta
npx -y sculta-3d@0.6.0 eval --unit mm --scene --out out/rounds.glb k2_rounds.sculta
blender -b --factory-startup --python export_web.py
blender -b --factory-startup --python anim.py -- strip --export-web
cd web; npm ci; npm run build
```

## 참고 자료와 출처

- 외형: [Daewoo K2 rifle 1 noBG.png](https://commons.wikimedia.org/wiki/File:Daewoo_K2_rifle_1_noBG.png), Shotgunlee, CC BY-SA 4.0
- 우측면 배치: [Daewoo K2 rifle 2.jpg](https://commons.wikimedia.org/wiki/File:Daewoo_K2_rifle_2.jpg), Shotgunlee, CC BY 3.0
- 분해 순서: [DR200 사용설명서](https://www.tiropratico.com/manuali-pdf/2015-D/Daewoo%20Dr200.pdf), [K2 분해 사진 블로그](https://regimentals.jugem.jp/?eid=1785)
- 제원: [Wikipedia: Daewoo Precision Industries K2](https://en.wikipedia.org/wiki/Daewoo_Precision_Industries_K2)
- 총몸 각인 글꼴: 나눔고딕 (SIL Open Font License)
- 뷰어: [three.js](https://threejs.org/) (MIT)

참고 사진과 설명서는 저장소에 포함하지 않았습니다.
