// Shared CSV helpers; all files contain only case metadata or aggregate statistics.
function escapeCell(value) {
  let text = value == null ? "" : String(value);
  if (/^[=+@-]/.test(text.trimStart()) || /^[\t\r\n]/.test(text)) text = "'" + text;
  return '"' + text.replace(/"/g, '""') + '"';
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function downloadRows(rows, filename) {
  const csv = "\uFEFF" + rows.map(row => row.map(escapeCell).join(",")).join("\r\n") + "\r\n";
  downloadBlob(new Blob([csv], { type: "text/csv;charset=utf-8" }), filename);
}

export async function downloadSearch(params) {
  const query = new URLSearchParams(params).toString();
  const response = await fetch("/api/case-explore/search/export?" + query, {
    credentials: "same-origin", cache: "no-store"
  });
  const type = response.headers.get("content-type") || "";
  if (!response.ok || !type.includes("text/csv")) {
    let message = "导出失败，请检查后端服务。";
    if (type.includes("json")) {
      const body = await response.json();
      if (body.msg) message = body.msg;
    }
    throw new Error(message);
  }
  downloadBlob(await response.blob(), "case-search.csv");
}

export function comparisonRows(result) {
  const rows = [
    ["统计指标", result.a.name, result.b.name],
    ["病例记录数", result.a.total, result.b.total],
    ["关联医院数", result.dimensions.hospital.distinct_a, result.dimensions.hospital.distinct_b],
    ["关联科室数", result.dimensions.department.distinct_a, result.dimensions.department.distinct_b],
    ["共同医院数", result.dimensions.hospital.shared_count, ""],
    ["共同科室数", result.dimensions.department.shared_count, ""],
    ["医院信息缺失数", result.dimensions.hospital.missing_a, result.dimensions.hospital.missing_b],
    ["科室信息缺失数", result.dimensions.department.missing_a, result.dimensions.department.missing_b],
    [],
    ["维度", "名称", "A组病例数", "B组病例数", "A组占比(%)", "B组占比(%)"]
  ];
  ["hospital", "department"].forEach(key => {
    const label = key === "hospital" ? "医院" : "科室";
    result.dimensions[key].rows.forEach(row => {
      rows.push([label, row.name, row.count_a, row.count_b,
        (row.count_a / result.a.total * 100).toFixed(2),
        (row.count_b / result.b.total * 100).toFixed(2)]);
    });
  });
  rows.push([], ["说明", "各维度最多导出20个高频名称；占比分母为各组全部病例记录。"],
    ["统计口径", "病例记录未进行业务去重，不代表患者人数或疾病发病率。"]);
  return rows;
}
