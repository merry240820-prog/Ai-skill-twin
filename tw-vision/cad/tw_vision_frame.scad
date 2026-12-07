// 90B TW 뒤집힘 비전검사 — 분할형 링 프레임 (파라메트릭, 단위 mm)
// OpenSCAD에서 열고 F6 → STL/STEP 내보내기. 가공 도면용 기준 형상.
// 좌표: X = 연선 진행 축(하류 +X), Z = 위, 라인 중심 높이 = line_h

line_h      = 1050;   // 바닥 ~ 연선 중심
cond_d      = 30;     // 검사 위치 연선 외경
wd          = 200;    // 렌즈 앞면 ~ 연선 표면
cam_angles  = [90, 210, 330];   // 1대: [90], 2대: [90, 270]
ring_od     = 620;
ring_id     = 180;
ring_t      = 10;
split_gap   = 0;      // 설치(분할) 상태 확인용: 예) 150
prof        = 40;     // 알루미늄 프로파일 40x40
stand_w     = 700;    // 폭 (Y)
stand_d     = 500;    // 깊이 (X)
stand_h     = 1400;
tunnel_d    = 240;
tunnel_l    = 120;

module half_ring(upper=true) {
    translate([0, 0, line_h + (upper ? split_gap/2 : -split_gap/2)])
    rotate([0, 90, 0])
    difference() {
        cylinder(d = ring_od, h = ring_t, center = true, $fn = 128);
        cylinder(d = ring_id, h = ring_t + 2, center = true, $fn = 96);
        // 반쪽만 남김 (상/하 2분할, 힌지는 Y+ 쪽)
        translate([upper ? 0 : -ring_od, -ring_od/2, -ring_t]) cube([ring_od, ring_od, ring_t*2]);
        // 카메라 브래킷 장공 (반경 방향 ±30)
        for (a = cam_angles) if ((sin(a) >= 0) == upper)
            rotate([0, 0, -a]) translate([ring_od/2 - 70, 0, 0]) hull() {
                translate([-30, 0, 0]) cylinder(d = 9, h = ring_t + 2, center = true, $fn = 24);
                translate([ 30, 0, 0]) cylinder(d = 9, h = ring_t + 2, center = true, $fn = 24);
            }
        // 스탠드 고정 볼트 4-M8
        for (y = [-1, 1], z = [-1, 1]) translate([z * 20, y * (ring_od/2 - 25), 0]) cylinder(d = 9, h = ring_t + 2, center = true, $fn = 24);
    }
}

module camera(a) {
    r0 = cond_d/2 + wd;
    translate([-70, 0, line_h + (sin(a) >= 0 ? split_gap/2 : -split_gap/2)])
    rotate([a - 90, 0, 0]) rotate([0, 0, 0]) {
        translate([0, 0, r0])        cylinder(d = 30, h = 40, $fn = 32);          // 렌즈 16mm
        translate([-14.5, -14.5, r0 + 40]) cube([29, 29, 42]);                    // 카메라 바디
        translate([-30, -30, r0 + 85]) cube([60, 60, 8]);                          // 브래킷
        translate([-5, -30, r0 + 85]) cube([10, 60, ring_od/2 - r0 - 85 + 10]);   // 브래킷 암 → 링
    }
}

module stand() {
    color("silver") {
        for (y = [-stand_w/2, stand_w/2 - prof]) {
            translate([-prof/2, y, 0]) cube([prof, prof, stand_h]);                    // 기둥
            translate([-stand_d/2, y, 0]) cube([stand_d, prof, prof]);                 // 바닥 레일
            translate([-prof/2, y, line_h - prof/2]) cube([prof, prof, prof]);         // 링 고정 블록
        }
        translate([-prof/2, -stand_w/2, stand_h - prof]) cube([prof, stand_w, prof]);  // 상부 빔
        for (x = [-stand_d/2, stand_d/2 - prof]) translate([x, -stand_w/2, 0]) cube([prof, stand_w, prof]);
    }
}

module tunnel() {
    color("white", 0.4) translate([-70 - tunnel_l/2, 0, line_h]) rotate([0, 90, 0])
        difference() { cylinder(d = tunnel_d, h = tunnel_l, $fn = 96); translate([0, 0, -1]) cylinder(d = tunnel_d - 6, h = tunnel_l + 2, $fn = 96); }
}

stand();
color("SteelBlue") { half_ring(true); half_ring(false); }
color("RoyalBlue") for (a = cam_angles) camera(a);
tunnel();
color("gray") translate([-800, 0, line_h]) rotate([0, 90, 0]) cylinder(d = cond_d, h = 1600, $fn = 48);   // 연선 (참고)
