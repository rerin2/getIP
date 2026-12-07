// 상세 패널의 '추정 위치' 묶음 (5단계): 결론, 신뢰도 배지, 근거 목록, 주의 문구, 다음 할 일. 외부 문자열은 textContent로만 넣는다.

export const CONFIDENCE_TEXT = { high: '높음', medium: '보통', low: '낮음', unknown: '모름' }; // 신뢰도 글자
const ROLE_TEXT = { chosen: '채택', check: '검증', rejected: '제외', info: '참고' }; // 근거 역할 글자

// 요소 하나 만들기 (글자는 textContent로)
function el(tag, className, text) {
  const node = document.createElement(tag); // 요소
  if (className) node.className = className; // 모양
  if (text !== undefined && text !== null) node.textContent = String(text); // 글자로만
  return node; // 완성
}

// 신뢰도 배지
export function confidenceBadge(confidence) {
  return el('span', `badge conf-${confidence}`, `신뢰도 ${CONFIDENCE_TEXT[confidence] || confidence}`); // 색은 CSS가 정함
}

// est: 서버가 계산한 result.estimate. 없으면 null
export function renderEstimate(est) {
  if (!est) return null; // 5단계 이전 서버 응답 등
  const box = el('div', 'estimate'); // 묶음
  const head = el('div', 'estimate-head'); // 결론 줄
  head.append(confidenceBadge(est.confidence), el('strong', '', est.label)); // 배지 + 결론
  if (est.cdn) head.append(el('span', 'muted small', `CDN: ${est.cdn}${est.is_anycast ? ' (DB 위치를 믿을 수 없는 주소)' : ''}`)); // 사업자 (애니캐스트·CDN 거점 모두 해당)
  box.append(head); // 추가
  if (est.evidences && est.evidences.length) {
    const ul = el('ul', 'evidence'); // 근거 목록
    for (const ev of est.evidences) {
      const li = el('li', `role-${ev.role}`); // 한 줄 (역할별 모양)
      li.append(el('span', 'role', ROLE_TEXT[ev.role] || ev.role), document.createTextNode(ev.summary)); // 역할 + 설명
      ul.append(li); // 추가
    }
    box.append(ul); // 목록 추가
  }
  if (est.warnings && est.warnings.length) {
    const warn = el('div', 'warnings'); // 주의 상자
    const ul = el('ul'); // 목록
    for (const w of est.warnings) ul.append(el('li', '', w)); // 한 줄씩
    warn.append(ul); // 조립
    box.append(warn); // 추가
  }
  if (est.hint) box.append(el('p', 'note', est.hint)); // 다음 할 일
  return box; // 완성
}
