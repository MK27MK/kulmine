// The LaTeX snippets of a new knowledge base. Options: m inside math, t outside it, A as soon as you type the trigger
// (without A, on Tab), r the trigger is a regular expression, w only as a whole word. $0, $1… are the places Tab jumps to.
export default [
  {trigger: "mk", replacement: "$$0$", options: "tAw"},
  {trigger: "dm", replacement: "$$\n$0\n$$", options: "tAw"},
  {trigger: "beg", replacement: "\\begin{$0}\n$1\n\\end{$0}", options: "mA"},

  {trigger: "//", replacement: "\\frac{$0}{$1}$2", options: "mA"},
  {trigger: "sq", replacement: "\\sqrt{ $0 }$1", options: "mA"},
  {trigger: "sr", replacement: "^{2}", options: "mA"},
  {trigger: "cb", replacement: "^{3}", options: "mA"},
  {trigger: "rd", replacement: "^{$0}$1", options: "mA"},
  {trigger: "_", replacement: "_{$0}$1", options: "mA"},
  {trigger: "text", replacement: "\\text{$0}$1", options: "mA"},
  {trigger: "([A-Za-z])(\\d)", replacement: "[[0]]_{[[1]]}", options: "rmA", priority: -1},
  {trigger: "([a-zA-Z])hat", replacement: "\\hat{[[0]]}", options: "rmA"},
  {trigger: "([a-zA-Z])bar", replacement: "\\bar{[[0]]}", options: "rmA"},
  {trigger: "([a-zA-Z])dot", replacement: "\\dot{[[0]]}", options: "rmA"},
  {trigger: "([a-zA-Z])vec", replacement: "\\vec{[[0]]}", options: "rmA"},

  {trigger: "sum", replacement: "\\sum_{${0:i=1}}^{${1:n}} $2", options: "mA"},
  {trigger: "prod", replacement: "\\prod_{${0:i=1}}^{${1:n}} $2", options: "mA"},
  {trigger: "lim", replacement: "\\lim_{ ${0:n} \\to ${1:\\infty} } $2", options: "mA"},
  {trigger: "dint", replacement: "\\int_{${0:0}}^{${1:1}} $2 \\, d${3:x} $4", options: "mA"},
  {trigger: "par", replacement: "\\frac{ \\partial ${0:y} }{ \\partial ${1:x} } $2", options: "m"},

  {trigger: "ooo", replacement: "\\infty", options: "mA"},
  {trigger: "+-", replacement: "\\pm", options: "mA"},
  {trigger: "**", replacement: "\\cdot", options: "mA"},
  {trigger: "...", replacement: "\\dots", options: "mA"},
  {trigger: "!=", replacement: "\\neq", options: "mA"},
  {trigger: ">=", replacement: "\\geq", options: "mA"},
  {trigger: "<=", replacement: "\\leq", options: "mA"},
  {trigger: "->", replacement: "\\to", options: "mA"},
  {trigger: "=>", replacement: "\\implies", options: "mA"},
  {trigger: "inn", replacement: "\\in", options: "mA"},
  {trigger: "([^\\\\])(${GREEK})", replacement: "[[0]]\\[[1]]", options: "rmA"},
  {trigger: "\\\\(${GREEK})([A-Za-z])", replacement: "\\[[0]] [[1]]", options: "rmA"},

  {trigger: "(", replacement: "($0)$1", options: "mA"},
  {trigger: "[", replacement: "[$0]$1", options: "mA"},
  {trigger: "{", replacement: "{$0}$1", options: "mA"},
  {trigger: "lr(", replacement: "\\left( $0 \\right) $1", options: "mA"},
  {trigger: "([pbBvV]mat)", replacement: "\\begin{[[0]]rix}\n$0\n\\end{[[0]]rix}", options: "rMA"},
  {trigger: "(cases|align)", replacement: "\\begin{[[0]]}\n$0\n\\end{[[0]]}", options: "rMA"},
];

export const variables = {
  "${GREEK}": "(?:alpha|beta|gamma|Gamma|delta|Delta|epsilon|varepsilon|zeta|eta|theta|Theta|iota|kappa|lambda|Lambda"
    + "|mu|nu|xi|pi|rho|sigma|Sigma|tau|phi|varphi|Phi|chi|psi|omega|Omega)",
};
