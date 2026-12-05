SCREEN = """
#version 330
out vec2 uv;
void main() {
    vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    uv = p;
    gl_Position = vec4(p * 2.0 - 1.0, 0, 1);
}
"""

PROJECTION = """
uniform vec2 stage;
uniform float aspect, stage_scale;
vec3 project(vec3 p) {
    float depth = max(4.5, 11.6 - p.z);
    return vec3(vec2(p.x / aspect, p.y) * (2.39 * stage_scale / depth) + stage,
                clamp(depth / 20.0, 0., .98));
}
mat2 rotate2(float a) {
    return mat2(cos(a), sin(a), -sin(a), cos(a));
}
"""

BACKGROUND = """
#version 330
in vec2 uv;
out vec4 pixel;
uniform vec2 root, center;
uniform vec3 aura, hot;
uniform float t, aspect, beat, scatter, burst, focus, start, height, gift;
float lineGlow(float d, float core) { return exp(-abs(d) / core); }
float value(vec2 x) {
    return fract(sin(dot(x, vec2(127.1, 311.7))) * 43758.5453);
}
float noise(vec2 x) {
    vec2 i = floor(x), f = fract(x);
    f = f * f * (3. - 2. * f);
    return mix(mix(value(i), value(i + vec2(1, 0)), f.x),
               mix(value(i + vec2(0, 1)), value(i + vec2(1, 1)), f.x), f.y);
}
float quad(vec2 q, vec2 h) {
    vec2 d = abs(q) - h;
    return 1. - smoothstep(-.0015, .0015, max(d.x, d.y));
}
void main() {
    vec2 p = (uv - center) * vec2(aspect, 1.);
    vec2 g = (uv - root) * vec2(aspect, 1.);
    float grain = value(gl_FragCoord.xy + floor(t * 4.) * 21.) - .5;
    float n = noise(p * vec2(4, 7) + vec2(t * .035, -.4));
    float n2 = noise(p * 10. - vec2(t * .04, t * .023));
    float horizon = -.107 + .085 * sin(p.x * 2.7 + t * .15);
    float plume = exp(-pow((p.y - horizon) * (5.3 + n * 4.8), 2.0)) * exp(-p.x * p.x * 1.9);
    float cloud = exp(-dot(p * vec2(1.12, 1.08), p * vec2(1.12, 1.08)) * 4.0);
    vec3 col = vec3(.010, .007, .019);
    col += aura * ((.038 + n * .035) * cloud + plume * max(.02, (n * .75 + n2 * .25 - .33)) * (.135 + .085 * scatter));
    col += vec3(.012, .008, .039) * exp(-dot(p + vec2(.40, -.15), p + vec2(.40, -.15)) * 2.);
    float floorLight = exp(-dot(g*vec2(2.4, 12.),g*vec2(2.4, 12.)));
    col += aura * floorLight * (.065 + .04 * beat) * (1.-focus*.64);
    col += hot * exp(-dot(g*vec2(6., 26.),g*vec2(6., 26.))) * .091 * start;
    float mist = exp(-pow(g.x / (.054 + max(0.,g.y)*.50), 2.)) * exp(-abs(g.y)*5.5);
    col += mix(aura,hot,.40)*mist*.043*start*(1.-scatter*.90);
    float r = length(g * vec2(1., 4.3));
    for (int i = 0; i < 4; ++i) {
        float radius = .16 + float(i) * .043;
        float angle = atan(g.y * 4.3, g.x);
        float dashes = .48 + .52 * pow(max(0., cos(angle * (14. + float(i) * 7.) + t * .28)), 2.);
        col += aura * dashes * (.13 - float(i) * .024) * lineGlow(r - radius, .0012) * (1.-focus*.86);
    }
    float radius = .10 + (1. - burst) * .75;
    col += aura * lineGlow(r - radius, .005 + (1. - burst) * .009) * burst * .58;
    float streak = exp(-abs(p.x) * 52.) * exp(-abs(p.y) * 4.);
    col += hot * streak * burst * burst * .46;
    col += hot * exp(-dot(p, p) * 42.) * burst * .55;
    col *= 1. - .37 * smoothstep(.22, .91, length((uv-.5) * vec2(1.3, 1.0)));
    col *= 1. - .48 * focus;

    vec2 box = (g - vec2(0., .083 + sin(t * 2.6) * .008)) / max(.55, height);
    if (gift > .002) {
        vec2 base = box - vec2(0., -.012);
        float shadow = exp(-length(box * vec2(14., 22.))) * gift;
        col += aura * shadow * .31;
        float body = quad(base, vec2(.054, .041));
        float lid = quad(box - vec2(0., .033 + .048 * (1. - gift)), vec2(.060, .015));
        vec3 foil = mix(aura * .38, hot * .70, smoothstep(.005, .04, base.x));
        float ribbon = quad(vec2(base.x, 0), vec2(.008, 1));
        float rim = quad(base, vec2(.055, .042)) - quad(base, vec2(.052, .039));
        col = mix(col, mix(foil, hot * 1.19, max(ribbon, rim * .47)), body * gift);
        col = mix(col, mix(aura * .72, hot * 1.4, max(ribbon, .38)), lid * gift);
        vec2 loop = vec2(abs(box.x)-.016, box.y-.056 - .048 * (1.-gift));
        loop.y -= loop.x * .45;
        col += hot * lineGlow(length(loop * vec2(1., 1.78))-.013, .002) * gift * .9;
    }
    pixel = vec4(max(vec3(0), col + grain * .008), 1.);
}
"""

POINTS_VERTEX = """
#version 330
in vec3 original, dispersed;
in vec4 meta;
uniform float t, phi, scatter, focus, flare, growth, reflect_mode, pixels, energy;
out vec3 point_color;
out vec4 args;
uniform vec3 aura, hot, frost;
""" + PROJECTION + """
void main() {
    float id = meta.x, size = meta.y, kind = meta.z, tint = meta.w;
    vec3 p = original;
    float alpha = 1.;
    float breeze = sin(t * (1.04 + id * .36) + id * 64. + p.y);
    if (kind == 3.) {
        p.y = mod(p.y + 4.8 - t * (.20 + id * .33), 9.6) - 4.8;
        p.x += sin(t * .42 + id * 40.) * (.30 + id * .19);
        alpha = .36 * (.24 + tint * .76);
        p.x *= max(1.0, aspect * .70);
    } else if (kind == 4.) {
        p.xz = rotate2(phi * .33) * p.xz;
        alpha = .53;
    } else {
        vec3 nebula = dispersed;
        nebula.xz = rotate2(t * .13 + original.y * .08) * nebula.xz;
        nebula.xy = rotate2(scatter * .24 + sin(t * .29) * .14) * nebula.xy;
        nebula *= 1.0 + .28 * flare;
        nebula.x *= clamp(aspect / 1.43, .54, 1.07);
        p = mix(p, nebula, scatter);
        p.xz = rotate2(phi * mix(1., .7, scatter)) * p.xz;
        p += vec3(breeze * .024, sin(t * 1.1 + id * 43.) * .035, .02 * breeze) * (1. + scatter * 1.5);
        float level = (original.y + 3.53) / 7.02;
        alpha = smoothstep(level - .105, level + .005, growth);
        float sweep = exp(-abs(level - growth) * 17.);
        alpha *= 1. + sweep * (1.0 - step(.995, growth)) * .98;
        if (kind == 5.) alpha *= scatter * scatter * (.6 + flare * 1.2);
    }
    if (reflect_mode > .5) {
        alpha *= .13 * exp(-max(0., p.y + 3.55) * 1.05) * (1. - scatter) * (1. - focus);
        p.y = -3.56 - (p.y + 3.56) * .48;
        p.x += sin(p.y * 63. + t * 2.) * .067;
    }
    vec3 pos = project(p);
    gl_Position = vec4(pos, 1);
    float depth = max(4.5, 11.6 - p.z);
    float twinkle = .46 + .64 * pow(.5 + .5 * sin(t * (1.6 + id * 3.) + id * 97.), 4.);
    vec3 mixed = mix(aura, hot, smoothstep(.32, .81, tint));
    point_color = mix(mixed, frost, smoothstep(.77, .995, tint) * .91);
    if (kind == 1.) {
        point_color = mix(hot, frost, .25 + tint * .74);
        twinkle = .75 + .66*pow(.5 + .5*cos(p.y*6.9-t*3.7 + id*.56),3.);
    }
    if (kind == 3.) point_color = mix(aura, frost, .77);
    if (kind == 4.) point_color = mix(aura, hot, .41);
    gl_PointSize = clamp(size * pixels * (10.0 / depth) * (1. + flare * .22), 1., 64.);
    args = vec4(alpha * twinkle * (1. - focus * .80) * (1. + energy * .08), kind, id, tint);
}
"""

POINTS_FRAGMENT = """
#version 330
in vec3 point_color;
in vec4 args;
out vec4 pixel;
void main() {
    vec2 p = gl_PointCoord * 2. - 1.;
    float d = length(p);
    float halo = exp(-d*d*5.8) * (1.-smoothstep(.67, 1., d));
    float core = exp(-d*d*21.);
    float intensity = .21 * halo + .79 * core;
    if (args.y == 0.) intensity = .10 * halo + .97 * core;
    if (args.y == 1.) intensity = .23 * halo + 1.27 * core;
    if (args.y == 2.) {
        vec2 axis = abs(p);
        float ray = (exp(-axis.x * 36.) + exp(-axis.y * 36.)) * exp(-d * 2.9);
        float gem = exp(-pow((axis.x + axis.y) * 4.4, 2.));
        intensity = .19 * halo + .94 * gem + ray * (.23 + .40 * args.w);
    }
    if (args.y == 3.) intensity *= .66;
    pixel = vec4(point_color * intensity * args.x, 1.);
}
"""

STAR = """
#version 330
in vec2 uv;
out vec4 pixel;
uniform vec2 location;
uniform vec3 hot, aura;
uniform float aspect, t, opacity, size, energy, pulse;
float flare(vec2 p) {
    vec2 d = abs(p);
    return (exp(-d.x * 116. - d.y * 1.8) + exp(-d.y * 150. - d.x * 2.8)) * .46;
}
void main() {
    vec2 p = (uv - location) * vec2(aspect, 1.) / size;
    float r = length(p);
    float phase = atan(p.x, p.y) * .7957747;
    float cell = abs(fract(phase+.5)-.5)*2.;
    float a = cell * .6283185;
    float w = .49 * .218 * sin(.6283185) / (.218*sin(.6283185-a)+.49*sin(a));
    float core = 1.-smoothstep(-.015, .012, r - w);
    float edge = exp(-abs(r - w) * 117.);
    float bevel = mix(.34, 1., smoothstep(.13, .78, fract(phase+.5)));
    float silver = .76 + .24 * sin(t * 3.6 + phase * 2. + r * 4.);
    vec3 color = hot * (core * bevel * (.97 + .25 * energy) + edge * .86);
    color += mix(hot, aura, .46) * exp(-r * 3.8) * (.83 + pulse * 1.1);
    color += vec3(1., .91, .76) * flare(p) * silver;
    color += hot * flare(vec2((p.x+p.y)*.707, (p.y-p.x)*.707))*exp(-r * 1.1)*.32;
    color += hot * exp(-abs(r - (0.78 + pulse*.38))*125.) * (.12 + pulse*.22);
    pixel = vec4(color * opacity, 1.);
}
"""

PHOTO_VERTEX = """
#version 330
in vec2 corner;
out vec2 uv;
uniform vec2 center, extent;
uniform float roll, yaw, aspect;
void main() {
    uv = corner * .5 + .5;
    vec2 q = corner * extent;
    q.x *= cos(yaw);
    q /= 1. + corner.x * sin(yaw) * .145;
    q.x *= aspect;
    q = mat2(cos(roll), sin(roll), -sin(roll), cos(roll)) * q;
    q.x /= aspect;
    gl_Position = vec4(q + center, 0, 1);
}
"""

PHOTO_FRAGMENT = """
#version 330
in vec2 uv;
out vec4 pixel;
uniform sampler2D picture;
uniform vec3 accent;
uniform float opacity, t, selected;
void main() {
    vec2 p = uv;
    vec2 shape = abs(p-.5) - vec2(.452, .464);
    float edge = length(max(shape, vec2(0))) + min(max(shape.x, shape.y), 0.) - .012;
    float mask = 1.-smoothstep(-.004, .003, edge);
    float shadow = exp(-max(0., edge) * 95.) * .71;
    vec3 paper = mix(vec3(.84, .75, .69), vec3(1., .95, .87), p.y * .53 + p.x * .14);
    float rim = exp(-abs(edge+.002) * 250.);
    paper += accent * rim * (.19 + selected * .23);
    float lip = .061;
    vec2 inner = (p - vec2(lip, .150)) / vec2(1.-lip*2., .786);
    if (all(greaterThan(inner,vec2(0))) && all(lessThan(inner,vec2(1)))) {
        vec3 source = texture(picture, vec2(inner.x, 1.-inner.y)).rgb;
        paper = source * (1. + .06 * selected);
    }
    float line = 1.-smoothstep(.0007,.002,abs(p.y-.085));
    paper = mix(paper, vec3(.47,.26,.30), line * smoothstep(.11,.13,p.x) * (1.-smoothstep(.56,.66,p.x))*.64);
    vec2 mark = abs((p-vec2(.862,.087))*vec2(1.,1.19));
    paper = mix(paper, vec3(.55,.29,.34), (1.-smoothstep(.012,.016,mark.x+mark.y))*.88);
    pixel = vec4(mix(vec3(.025, .009, .034), paper, mask), opacity * max(mask, shadow));
}
"""

HIGHLIGHTS = """
#version 330
in vec2 uv;
out vec4 pixel;
uniform sampler2D source;
uniform vec2 half_texel;
vec3 highlight(vec2 p) {
    vec3 c = texture(source, p).rgb;
    float peak = max(c.r, max(c.g, c.b));
    return c * smoothstep(.22, .49, peak);
}
void main() {
    // Prefilter each incoming texel before averaging to retain bright subpixels.
    vec3 c = highlight(uv - half_texel) + highlight(uv + half_texel);
    c += highlight(uv + vec2(-half_texel.x, half_texel.y));
    c += highlight(uv + vec2(half_texel.x, -half_texel.y));
    pixel = vec4(.25 * c, 1.);
}
"""

BLUR = """
#version 330
in vec2 uv;
out vec4 pixel;
uniform sampler2D source;
uniform vec2 step_size;
void main() {
    vec3 c = texture(source, uv).rgb * .227027;
    c += (texture(source, uv + step_size*1.384615).rgb + texture(source, uv - step_size*1.384615).rgb) * .316216;
    c += (texture(source, uv + step_size*3.230769).rgb + texture(source, uv - step_size*3.230769).rgb) * .070270;
    pixel = vec4(c, 1.);
}
"""

COMPOSITE = """
#version 330
in vec2 uv;
out vec4 pixel;
uniform sampler2D scene, near_glow, far_glow;
uniform float bloom;
void main() {
    vec3 c = texture(scene, uv).rgb + bloom * (
        texture(near_glow, uv).rgb * .68 + texture(far_glow, uv).rgb * .42);
    c = 1.-exp(-c * 1.09);
    c = pow(max(c,vec3(0)),vec3(.82));
    pixel = vec4(c,1.);
}
"""

UI = """
#version 330
in vec2 uv;
out vec4 pixel;
uniform sampler2D overlay;
void main() { pixel = texture(overlay, vec2(uv.x, 1.-uv.y)); }
"""

FIREWORK_VERTEX = """
#version 330
in vec4 launch;
uniform float age, pixels;
uniform vec3 hot, frost;
out vec3 color;
out float strength;
""" + PROJECTION + """
void main() {
    float timer = age - launch.z;
    float delay = floor(launch.w*8.)/62.;
    float life = max(0.,timer-delay);
    float t = 1.0-exp(-3.5*life);
    float side = sign(launch.z-.15);
    vec3 p = vec3(side*(2.45 + launch.z*1.46), .74 + launch.z*2.95, .8);
    p.x *= min(aspect,.98);
    p.xy += vec2(cos(launch.x),sin(launch.x)) * launch.y * t;
    p.y -= .95 * life*life;
    p.z += sin(launch.w*84.) * t;
    vec3 q = project(p);
    gl_Position = vec4(q,1.);
    gl_PointSize = (2.2 + 5.2*pow(fract(launch.w*124.),4.))*pixels;
    strength = smoothstep(0., .13, timer) * step(0., timer-delay) * exp(-2.40*life) *
               (.64+.51*sin(launch.w*172. + life*28.));
    color = mix(hot, frost, fract(launch.w*91.));
}
"""

FIREWORK_FRAGMENT = """
#version 330
in vec3 color;
in float strength;
out vec4 pixel;
void main() {
    vec2 p = gl_PointCoord*2.-1.;
    float d = dot(p,p);
    pixel = vec4(color * strength * (1.3 * exp(-d*13.) + .36*exp(-d*3.8)),1.);
}
"""
