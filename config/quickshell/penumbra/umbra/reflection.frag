#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float time;
    // 0–1: the music's loudness; the lane widens and its crests flare with it.
    float level;
};

void main() {
    vec2 uv = qt_TexCoord0;
    // Crests crowd together toward the far bank.
    float distanceFromShore = sqrt(uv.y + 0.015);
    // Under the eclipse (x 1856 of 2560).
    float across = uv.x - 0.725;
    float sway = sin(13.0 * uv.y - 0.5 * time) + 0.45 * sin(26.0 * uv.y + 0.65 * time);
    across += distanceFromShore * 0.012 * sway;
    float breadth = (0.014 + distanceFromShore * 0.052) * (1.0 + 0.35 * level);
    float lane = exp(-across * across / (breadth * breadth));

    // Moving crests catch the corona in broken horizontal strokes.
    float winding = 0.55 * sin(40.0 * uv.x + 9.0 * uv.y - time);
    float phase = 167.0 * distanceFromShore - 1.7 * time + winding;
    float crest = smoothstep(0.78 - 0.1 * level, 0.995, cos(phase));
    float broken = sin(158.0 * uv.x + 43.0 * uv.y + 1.1 * time)
                 + sin(83.0 * uv.x - 71.0 * uv.y - 0.9 * time);
    float strokes = crest * smoothstep(-0.65, 0.9, broken);
    float light = lane * strokes * (0.2 + 0.22 * level);

    float glints = smoothstep(0.86 - 0.08 * level, 1.0, cos(1.57 * phase + broken))
                 * smoothstep(0.76, 0.99, sin(430.0 * uv.x + 2.4 * time + phase));
    float silver = sqrt(lane) * glints * (0.04 + 0.05 * level);
    float alpha = min(0.9, light + silver) * smoothstep(0.0, 0.027, uv.y) * qt_Opacity;
    vec3 tint = mix(vec3(0.71, 0.60, 0.97), vec3(0.95, 0.91, 1.0), silver / (light + silver + 0.001));
    fragColor = vec4(tint * alpha, alpha);
}
