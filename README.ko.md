# 스테이블코인 정산 적합성 시험

**합계는 맞습니다. 가맹점마다 맞을까요?** [English](README.md)

정산 이체 한 건이 여러 가맹점의 대금을 함께 담는 경우가 많습니다. 이체 금액이 원장 합계와 같으면
배치가 끝난 것처럼 보입니다. 환불을 다른 가맹점에서 차감했을 때도, 지급 한 건을 두 배치에 함께
썼을 때도, 운영사 말고는 이체를 본 곳이 없을 때도 화면은 똑같습니다.

이 저장소는 정산 배치를 마감해도 되는지 판단하는 소프트웨어를 시험합니다. 판정 규칙, 정답이 정해진
합성 사례, 규칙을 따로 구현한 프로그램 두 개, 그리고 외부 구현을 채점하는 실행기를 담았습니다.

영수증 한 건 190 USDC를 지급하는 세 가지 경우입니다.

| | 받을 금액 | 정상 | 뒤바뀜 | 기록 없음 |
| --- | ---: | ---: | ---: | ---: |
| 가맹점 A | 90 | 90 | **100** | 모름 |
| 가맹점 B | 100 | 100 | **90** | 모름 |
| 영수증 | 190 | 190 | 190 | 190 |
| 합계만 비교 | | 같음 | 같음 | 같음 |
| 가맹점별 비교 | | `FIXTURE_MATCH` 합성 일치 | `BLOCK` 차단 | `INCONCLUSIVE` 미확인 |

## 실행 방법

Python 3.10 이상이면 추가 설치 없이 실행됩니다.

```sh
git clone https://github.com/minikwave/stablecoin-settlement-conformance
cd stablecoin-settlement-conformance

python -m settlement_evidence evaluate corpus/inputs/payout-close-v1/swapped.json
python -m settlement_evidence.demo    # http://127.0.0.1:8080/ko 에서 전체 사례 확인
```

## 내 구현 시험하기

입력 하나를 표준 입력으로 받아 보고서를 출력하는 프로그램을 만듭니다. 언어는 자유롭게 고르면
됩니다. 그다음 아래처럼 실행합니다.

```sh
python -m settlement_evidence conformance -- 내-프로그램 --옵션
```

```text
contract                    verdict     core     full   replay  rejects
settlement-evidence/v1          6/6      6/6      6/6      6/6      3/3
payout-close-fixture/v1         3/3      3/3      3/3      3/3      2/2
payout-close-fixture/v2       38/38    38/38    38/38    38/38    13/13
all                           47/47    47/47    47/47    47/47    18/18

closed although it must not close: 0 of 36
held back although it must close:  0 of 11
```

SQL 작업이나 제품 안에서 판정이 돌아간다면 사례마다 보고서 파일을 하나씩 만들고 `--results`에 폴더를
지정합니다. 두 방식과 각 열의 뜻은 [docs/CONFORMANCE.md](docs/CONFORMANCE.md)에 있습니다.

판정 규칙은 문서 세 개로 나뉩니다. 문서는 영문입니다.

- [정산 마감 v2](docs/PAYOUT_CLOSE_V2.md): 영수증 여러 건, 나눠 지급, 다음 배치 환불, 독립 관측을
  다룹니다. 여기부터 읽으시면 됩니다.
- [정산 마감 v1](docs/PAYOUT_CLOSE_V1.md): 위의 세 가지 경우입니다.
- [주문 한 건 비교](docs/ORDER_EVIDENCE_V1.md): 판매액에서 환불과 수수료를 뺀 금액을 지급액과 비교합니다.

## 사례 구성

보고서를 내야 하는 입력 47건과 거부해야 하는 입력 18건입니다. 사례별 설명은
[docs/CASES.md](docs/CASES.md)에 있고, 데모 화면에서는 한국어로 볼 수 있습니다.

- 환불을 다른 가맹점이나 다른 배치에서 차감했거나 아예 빠뜨린 경우
- 여러 영수증으로 나눠 지급했거나, 일부가 빠졌거나, 두 배치에서 함께 쓴 지급
- 반복되거나, 서로 어긋나거나, 식별자가 없는 기록
- 자산, 소수 자릿수, 네트워크가 다른 기록
- 관측되지 않았거나, 확정 전이거나, 내용이 엇갈리거나, 운영사만 확인한 영수증
- 부동소수점으로 계산하면 차이가 사라지는 금액
- 비교할 행이 하나도 없는 배치

마감하면 안 되는 정산 마감 사례 32건 가운데 21건이 합계 비교를 통과합니다. 이런 일이 생기는 상황을
골라 만든 사례이므로, 이 숫자는 코퍼스의 구성을 나타냅니다.

## 정답 검증 방법

- **판정기와 따로 적은 정답**: 사례마다 규칙을 근거로 정한 정답을 별도로 적어 두고, 시험에서 판정기
  결과와 대조합니다.
- **두 번의 구현**: [Node.js 구현](implementations/node)은 Python 코드 대신 문서를 보고 작성했습니다.
  전체 사례와 무작위 입력 180,000건에서 두 구현의 결과가 같습니다. 두 구현 모두 같은 팀이 만들었으므로
  외부에서 만든 구현이 더해지면 검증이 한층 단단해집니다.
- **일부러 심은 실수**: 반복된 행을 두 번 세거나 운영사의 자기 확인을 믿는 것처럼 흔한 실수 36가지를
  판정기에 하나씩 심었습니다. 모두 한 건 이상의 사례에서 드러납니다.

실행 명령, 환경, 결과는 [docs/VERIFICATION.md](docs/VERIFICATION.md)에 정리했습니다.

## 일치 판정의 범위

`FIXTURE_MATCH`는 합성 기록끼리 서로 맞는다는 뜻입니다. 이 저장소가 다루는 범위는 기록의 산술과
식별자 대조까지이며, 영수증 인증, 체인 조회, 확정 확인, 자금 이동은 실제 시스템의 몫입니다. 실제
네트워크 이름이 든 입력은 받지 않습니다. 운영 시스템이 더 갖춰야 할 항목은
[docs/BOUNDARIES.md](docs/BOUNDARIES.md)에 있습니다.

코퍼스 통과는 이 사례들과 판정이 같다는 뜻으로만 써 주십시오.

## 다른 프로젝트와의 관계

용어는 [PayChain](https://paychain-labs.payprotocol.io/)이 공개한 설명을 따릅니다. PayChain은 실행
결과를 영수증으로 남기고, 영수증을 배치로 묶어 온체인에 앵커링합니다. 이 저장소는 그다음 질문을
다룹니다. 영수증과 앵커는 무엇이 기록됐는지를, 지급 명세는 누가 받았는지를 보여 줍니다. 독립적으로
만든 시험 도구이며 PayChain 시스템과 연결하지 않고 동작합니다.

| 프로젝트 | 다루는 질문 | 이 저장소와의 차이 |
| --- | --- | --- |
| [softledger-mcp](https://github.com/minikwave/softledger-mcp) | 이 환불은 어느 지급에서 차감됐고 근거는 무엇인가 | 자체 데이터셋을 가진 판정 엔진입니다. 이 저장소는 모든 엔진을 시험하는 사례집입니다 |
| [verification-core](https://github.com/minikwave/verification-core) | 결제 결과를 받은 에이전트가 다음 행동을 해도 되는가 | 행동 하나를 판단합니다. 이 저장소는 여러 가맹점이 든 배치를 마감합니다 |
| [nxtn-receipts](https://github.com/minikwave/nxtn-receipts) | 주문 한 건의 온체인 이체가 지급 파일과 맞는가 | 공개 체인 데이터를 읽습니다. 이 저장소는 합성 데이터만 씁니다 |

## 기여

새로운 사례와 다른 언어로 된 구현을 가장 반깁니다. 방법은 [CONTRIBUTING.md](CONTRIBUTING.md)에
있습니다. 실제 정산 기록은 첨부하지 말아 주십시오.

## 라이선스

[Apache License 2.0](LICENSE)을 따릅니다. Copyright 2026 Blockwave Labs Co., Ltd. 자세한 내용은
[NOTICE](NOTICE)에 있습니다.
