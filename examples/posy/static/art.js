// Original botanical illustrations. Each arrangement uses the same paper shapes.
const art = (() => {
  const repeat = (n, draw) =>
    Array.from({ length: n }, (_, i) => draw(i)).join("");
  const group = (x, y, a, s, body) =>
    '<g transform="translate(' +
    x +
    " " +
    y +
    ") rotate(" +
    a +
    ") scale(" +
    s +
    ')">' +
    body +
    "</g>";
  const path = (d, c, stroke = "none", w = 1) =>
    '<path fill="' +
    c +
    '" d="' +
    d +
    '" stroke="' +
    stroke +
    '" stroke-width="' +
    w +
    '" stroke-linecap="round"/>';
  const line = (d, c, w) => path(d, "none", c, w);
  const dot = (x, y, r, c) =>
    '<circle cx="' + x + '" cy="' + y + '" r="' + r + '" fill="' + c + '"/>';
  const svg = (box, stuff) =>
    '<svg aria-hidden="true" viewBox="0 0 ' +
    box +
    '" xmlns="http://www.w3.org/2000/svg">' +
    stuff +
    "</svg>";
  const forest = "#244d39",
    dark = "#223d30",
    grass = "#6c8c4c",
    fern = "#416a45",
    lime = "#a1b460",
    pink = "#ffb3bb",
    coral = "#ff7859",
    cream = "#fffdf3",
    gold = "#ffb733",
    red = "#db492e";
  const leaf = (x, y, a, s, c) =>
    group(
      x,
      y,
      a,
      s,
      path("M0 0 Q-46 -26 -9 -99 Q28 -47 0 0", c) +
        line("M0 0 Q-11 -47 -9 -89", "#ffffff45", 1.2),
    );
  function flower(x, y, r, a, c, b, shape = 0, simple = false) {
    let n = [7, 12, 6, 9][shape],
      petal = [
        "M-4 5 C-15 -9 -35 -34 -18 -44 Q-9 -51 1 -47 C13 -54 31 -39 22 -26 Q17 -9 5 5Z",
        "M0 2 C-9 -5 -14 -49 -2 -51 C12 -56 12 -13 0 2Z",
        "M-1 4 Q-39 -13 -25 -38 Q-18 -52 -6 -48 Q-2 -54 13 -50 Q35 -51 28 -28 Q25 -10 3 5Z",
        "M0 0 C-19 -15 -25 -42 -5 -48 Q22 -56 14 -25 Q12 -13 0 0Z",
      ][shape];
    let petals = repeat(n, (i) =>
      group(
        0,
        0,
        (i * 360) / n + Math.sin(i) * 4,
        1 + 0.08 * Math.cos(5 * i),
        path(petal, i % 3 === 2 ? b : c) +
          (simple
            ? ""
            : line(
                "M0 -7 Q-3 -14 -5 -23 M1 -8 Q3 -18 1 -31 M3 -6 Q6 -12 8 -18",
                "#6f241727",
                1,
              )),
      ),
    );
    let core = shape === 1 ? gold : dark;
    let pollen = simple
      ? ""
      : repeat(21, (i) =>
          group(
            0,
            0,
            i * 137,
            1 + 0.17 * Math.cos(i * 3),
            line("M0 -5 L0 -14", core, 0.9) + dot(0, -14, 1.6, core),
          ),
        );
    return group(
      x,
      y,
      a,
      r / 50,
      petals +
        pollen +
        dot(0, 0, 11, core) +
        (simple
          ? ""
          : repeat(11, (i) =>
              group(
                0,
                0,
                i * 137,
                1,
                dot(i % 3, -3 - (i % 6), 1.2, shape === 1 ? "#cc6b31" : gold),
              ),
            )),
    );
  }
  function tulip(x, y, s, a, c, b) {
    return group(
      x,
      y,
      a,
      s,
      path(
        "M-29 -25 Q-32 15 -1 18 Q28 16 25 -30 Q13 -25 8 -16 L0 -37 L-12 -16Z",
        c,
      ) +
        path("M-30 -26 Q-4 -22 9 16 Q-24 25 -30 -26", b) +
        line("M-1 17 Q-15 4 -22 -14 M-3 15 Q6 -8 16 -14", "#9234264d", 1),
    );
  }
  function hero() {
    const stems = [
      [40, 150, 218],
      [107, 72, 244],
      [189, 127, 270],
      [245, 26, 312],
      [335, 85, 363],
      [417, 62, 432],
      [500, 20, 397],
      [549, 146, 420],
      [626, 44, 504],
      [589, 84, 512],
      [148, 30, 361],
      [314, 145, 437],
      [70, 211, 202],
      [465, 173, 405],
      [375, 9, 321],
      [228, 196, 314],
    ];
    const stem = stems
      .map(([x, y, b]) =>
        line(
          "M" +
            b +
            " 266 Q" +
            (x < b ? x + 20 : x - 18) +
            " " +
            (y + 50) +
            " " +
            x +
            " " +
            y,
          forest,
          2.4,
        ),
      )
      .join("");
    let foliage = [
      [170, 218, -63, 1.32, grass],
      [210, 221, -42, 1.55, forest],
      [231, 205, -12, 1.17, fern],
      [157, 159, -82, 1, fern],
      [134, 126, -22, 0.61, grass],
      [288, 162, -25, 1.2, grass],
      [282, 149, 22, 1.24, forest],
      [336, 170, 29, 1.7, fern],
      [396, 174, -8, 1.7, grass],
      [386, 237, 32, 1.9, forest],
      [454, 114, 58, 1.05, grass],
      [481, 191, 48, 1.54, fern],
      [516, 206, 68, 1.36, forest],
      [492, 215, 105, 1.5, grass],
      [552, 161, 6, 1.1, forest],
      [293, 250, -36, 1.64, forest],
      [271, 220, 17, 1.1, lime],
      [127, 204, -86, 1, forest],
      [100, 199, -58, 0.63, grass],
      [429, 187, -24, 0.94, fern],
      [204, 95, -38, 0.67, fern],
      [308, 199, 61, 1.36, grass],
      [274, 235, -74, 1.5, fern],
      [467, 218, 20, 1, grass],
      [357, 243, -16, 0.96, forest],
      [608, 191, 38, 1.06, fern],
    ]
      .map((p) => leaf(...p))
      .join("");
    let buds = [
      [50, 173],
      [154, 65],
      [173, 53],
      [189, 72],
      [137, 85],
      [116, 170],
      [90, 161],
      [264, 116],
      [276, 98],
      [254, 91],
      [478, 64],
      [503, 76],
      [529, 58],
      [510, 43],
      [578, 30],
      [592, 47],
      [611, 23],
      [460, 143],
      [468, 123],
      [446, 153],
      [349, 30],
      [375, 9],
      [385, 29],
    ];
    let sprigs = buds
      .map(
        ([x, y], i) =>
          line(
            "M" +
              (x + (x < 315 ? 41 : -41)) +
              " " +
              (y + 69) +
              " Q" +
              x +
              " " +
              (y + 18) +
              " " +
              x +
              " " +
              y,
            fern,
            1.4,
          ) + dot(x, y, 4 + (i % 4), i % 5 === 1 ? gold : cream),
      )
      .join("");
    return svg(
      "640 230",
      stem +
        foliage +
        sprigs +
        tulip(105, 74, 1.04, -39, coral, red) +
        tulip(249, 36, 1, -17, pink, "#f78a93") +
        flower(414, 59, 45, 16, cream, "#fff6de", 1) +
        tulip(513, 22, 1.24, 37, coral, "#ed593b") +
        flower(589, 84, 39, 12, pink, "#fc97a5", 3) +
        flower(153, 207, 40, -19, gold, "#ffcb54", 3) +
        flower(66, 133, 27, 12, cream, cream, 1) +
        flower(193, 126, 54, 13, pink, "#f6999a", 0) +
        flower(333, 100, 75, -14, coral, "#ff6446", 2) +
        leaf(319, 260, -38, 1.4, forest) +
        leaf(413, 251, 29, 1.45, fern) +
        leaf(553, 253, 58, 1.25, lime) +
        flower(530, 168, 66, -12, gold, "#ff9e32", 0) +
        tulip(289, 201, 1.08, -24, coral, red) +
        flower(392, 212, 59, 32, pink, "#fd949d", 2) +
        flower(226, 218, 41, 26, cream, "#fff7ec", 1) +
        flower(613, 228, 45, 47, coral, "#fc5e45", 2) +
        flower(465, 196, 29, -20, cream, cream, 1),
    );
  }
  const palettes = [
    [coral, "#ffae75", "#ffe4d2"],
    ["#ad8cdb", "#d4b5ed", "#eee7f7"],
    [gold, "#f98f18", "#fff0c5"],
    [pink, "#e66d88", "#ffe1e4"],
    [cream, "#ffc965", "#e1eadd"],
    ["#cb3750", coral, "#ffdfdc"],
    [cream, pink, "#e3ecd8"],
    ["#ffde67", "#ffa855", "#fff5d8"],
    ["#c05291", "#e3a4ea", "#f4def0"],
    ["#e57834", gold, "#f8e1c8"],
    ["#a8c7f9", cream, "#e5edf9"],
    ["#993350", "#d16169", "#f4dcdf"],
  ];
  function bunch(i) {
    let [c, b, bg] = palettes[i];
    let f = (x, y, r, a, color, shape) =>
      flower(x, y, r, a, color, color, shape, true);
    return svg(
      "100 100",
      '<rect x="-100" width="300" height="100" fill="' +
        bg +
        '"/>' +
        group(
          50,
          60,
          i % 2 ? 12 : -11,
          1,
          path("M-37 -15 L7 33 L35 -15 L-3 -33Z", "#c69961") +
            leaf(0, 5, -53, 0.56, forest) +
            leaf(0, -1, -14, 0.52, grass) +
            leaf(0, 7, 48, 0.56, forest) +
            leaf(0, 0, 23, 0.51, grass) +
            f(-20, -24, 14, 13, b, 3) +
            f(6, -33, 16, 4, c, 0) +
            f(22, -14, 13, -5, b, 3) +
            f(-3, -15, 17, 16, c, i % 3) +
            f(-30, -8, 8, 5, cream, 1) +
            f(12, -5, 10, 14, cream, 1) +
            f(-12, -37, 8, 8, cream, 1) +
            path("M-34 -4 L16 14 L6 35Z", "#edbd87") +
            path("M-10 10 L35 -7 L-5 33Z", "#ffe3b0") +
            line(
              "M-11 12 Q1 16 15 11 M1 14 Q-19 3 -11 16 Q-7 22 1 14 Q16 5 16 15 Q13 22 1 14 L-15 31 M1 14 L14 32",
              forest,
              2,
            ),
        ),
    );
  }
  return { hero, bunch };
})();
