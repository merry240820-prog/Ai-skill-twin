// 90B TW 뒤집힘 비전검사 — 다이·Former 사이 검사 모듈 (파라메트릭, 단위 mm)
// 조립도 TWV-ASM-001 과 같은 설계값. OpenSCAD 에서 F6 → STL/STEP 내보내기.
// 좌표: X = 다이 입구(0)에서 Former 쪽(+), Z = 위, 라인 중심 높이 line_h

line_h  = 1050;
r0      = 260;     // Former 소선 출구 반경
rd      = 16;      // 다이 입구 반경
fan_len = 1025;    // 다이 입구 ~ Former 면
di      = 300;     // 다이 입구 ~ 검사점
wd      = 250;     // 렌즈 앞면 ~ 소선
n_bob   = 18;      // 보빈 수
hood    = [200, 200, 190];
skirt   = wd - 60 - 50;          // 스커트 하단 ~ 소선 50

ri    = rd + (r0 - rd) * di / fan_len;
alpha = atan((r0 - rd) / fan_len);   // 소선 경사 → 모듈 틸트

module fan() {
    for (k = [0 : n_bob - 1]) {
        a = 360 * k / n_bob;
        color(k == 0 ? "red" : "silver")
        hull() {
            translate([0, rd * cos(a), line_h + rd * sin(a)]) sphere(d = 4, $fn = 8);
            translate([fan_len, r0 * cos(a), line_h + r0 * sin(a)]) sphere(d = 4, $fn = 8);
        }
    }
    color("SaddleBrown") translate([fan_len, 0, line_h]) rotate([0, 90, 0]) cylinder(r = 340, h = 70, $fn = 96);
    color("RoyalBlue") translate([-40, 0, line_h]) rotate([0, 90, 0]) cylinder(r = 70, h = 40, $fn = 64);
}

module module_head() {
    // 로컬: z+ = 소선에서 멀어지는 방향, 원점 = 보호창 중심
    color("LightGray") translate([-55, -55, 0]) cube([110, 110, 60]);            // 4 동축 조명
    color("LightBlue") translate([-55, -55, -3]) cube([110, 110, 3]);            // 5 보호창
    color("DimGray") translate([0, 0, 60]) cylinder(d = 32, h = 45, $fn = 32);   // 2 렌즈
    color("RoyalBlue") translate([-15, -15, 105]) cube([30, 30, 42]);            // 1 카메라
    color("Black") difference() {                                                // 7 차광 후드
        translate([-hood[0] / 2, -hood[1] / 2, 0]) cube([hood[0], hood[1], hood[2]]);
        translate([-hood[0] / 2 + 3, -hood[1] / 2 + 3, -1]) cube([hood[0] - 6, hood[1] - 6, hood[2] - 2]);
    }
    color("Black", 0.7) difference() {                                           // 9 흑막 스커트
        translate([-hood[0] / 2, -hood[1] / 2, -skirt]) cube([hood[0], hood[1], skirt]);
        translate([-hood[0] / 2 + 1, -hood[1] / 2 + 1, -skirt - 1]) cube([hood[0] - 2, hood[1] - 2, skirt + 2]);
    }
}

// 검사 모듈 배치: 검사점(di, 0, line_h+ri) 에서 소선면 법선 방향으로 wd
nrm = [-sin(alpha), 0, cos(alpha)];
head_pos = [di, 0, line_h + ri] + wd * nrm;
translate(head_pos) rotate([0, -alpha, 0]) module_head();

// 브래킷: 다이 스탠드 → 수직 포스트(13) → 수평 암(12) → 슬라이드(11) → 틸트(10)
top = head_pos[2] + (hood[2] + 40) * cos(alpha) + 30;
color("Silver") {
    translate([-120, -20, line_h + 180]) cube([40, 40, top + 20 - (line_h + 180)]);
    translate([-120, -20, top - 20]) cube([head_pos[0] + 180, 40, 40]);
    translate([head_pos[0] - 60, -60, top - 32]) cube([120, 120, 12]);
}
fan();
