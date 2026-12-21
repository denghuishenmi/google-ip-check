const REGION_KEEP_RE =
  /(美国|日本|新加坡|香港|台湾|韩国|英国|德国|法国|荷兰|加拿大|澳大利亚|澳洲|印度|马来西亚|泰国|越南|菲律宾|印尼|土耳其|瑞士|瑞典|芬兰|波兰|意大利|西班牙|巴西|阿根廷|墨西哥|阿联酋|迪拜|俄罗斯|US|USA|JP|SG|HK|TW|KR|UK|GB|DE|FR|NL|CA|AU|IN|MY|TH|VN|PH|ID|TR|CH|SE|FI|PL|IT|ES|BR|AR|MX|AE|RU|洛杉矶|圣何塞|硅谷|西雅图|纽约|东京|大阪|首尔|狮城|台北|伦敦|法兰克福|家宽|住宅|ISP|原生|IPLC|IEPL|\d+x)/gi;

export class ClientMasker {
  private ipMap = new Map<string, string>();
  private nodeMap = new Map<string, string>();
  private enabled: boolean;

  constructor(enabled: boolean) {
    this.enabled = enabled;
  }

  ip(val: string | null | undefined): string {
    if (!val) return "-";
    if (!this.enabled) return val;
    const key = val.trim();
    const existing = this.ipMap.get(key);
    if (existing) return existing;
    const idx = String(this.ipMap.size + 1).padStart(2, "0");
    let masked = `IP-MASK#${idx}`;
    if (key.includes(".")) {
      const parts = key.split(".");
      if (parts.length === 4) masked = `${parts[0]}.${parts[1]}.*.*#${idx}`;
    } else if (key.includes(":")) {
      const parts = key.split(":");
      masked = `${parts[0] || "2001"}:${parts[1] || "db8"}::#${idx}`;
    }
    this.ipMap.set(key, masked);
    return masked;
  }

  node(name: string): string {
    if (!this.enabled) return name;
    const existing = this.nodeMap.get(name);
    if (existing) return existing;
    const idx = String(this.nodeMap.size + 1).padStart(2, "0");
    const tags: string[] = [];
    const matches = name.matchAll(REGION_KEEP_RE);
    for (const m of matches) {
      const tok = m[0];
      if (!tags.some((t) => t.toLowerCase() === tok.toLowerCase())) tags.push(tok);
      if (tags.length >= 3) break;
    }
    const masked = `[已脱敏] ${tags.length ? tags.join(" ") : "节点"}-${idx}`;
    this.nodeMap.set(name, masked);
    return masked;
  }

  text(val: string | null | undefined): string {
    if (!val) return "";
    if (!this.enabled) return val;
    return val.replace(/\b(?:\d{1,3}\.){3}\d{1,3}\b/g, (m) => this.ip(m));
  }

  org(val: string | null | undefined): string {
    if (!val) return "-";
    return this.enabled ? "[已脱敏运营商]" : val;
  }

  coord(lat: number | null | undefined, lng: number | null | undefined): string {
    if (lat == null || lng == null) return "-";
    return this.enabled ? `${lat.toFixed(1)}, ${lng.toFixed(1)} (已模糊)` : `${lat}, ${lng}`;
  }
}

export function re2Escape(text: string): string {
  return text.replace(/([.\\+*?()|\[\]{}^$])/g, "\\$1");
}

export function buildWhitelistRegex(nodeNames: string[]): string {
  return nodeNames.filter(Boolean).map(re2Escape).join("|");
}

export function buildAnchorSnippet(regex: string, variableName = "GOOGLE_CLEAN_REGEX", groupName = "💎 纯净节点"): string {
  const safeVar = /^[A-Za-z_$][A-Za-z0-9_$]*$/.test(variableName) ? variableName : "GOOGLE_CLEAN_REGEX";
  const escaped = regex.replace(/\\/g, "\\\\").replace(/'/g, "\\'");
  return [
    "// @google-ip-check:whitelist:start",
    `// 分组建议: ${groupName}`,
    `const ${safeVar} = '${escaped}';`,
    "// @google-ip-check:whitelist:end",
  ].join("\n");
}
