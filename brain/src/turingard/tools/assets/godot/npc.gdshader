// Shared NPC material (humanario 6): one material per texture, every NPC its own look
// through per-instance uniforms (tint, wear, dirt, patches, facial hair). No texture per
// NPC. Mirror of the three.js viewer (viewer/npc_viewer.html, npcMaterial).
shader_type spatial;
render_mode cull_disabled;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform bool use_albedo = false;
uniform float uv_scale = 1.0;
uniform float roughness_value = 0.9;
uniform float alpha_scissor = 0.0;
uniform sampler2D heraldry_tex : source_color, filter_linear, repeat_disable;
uniform bool use_heraldry = false;
uniform sampler2D beard_mask : hint_default_black, filter_linear;
uniform bool use_beard = false;

// Packed in four vec4 slots: the compatibility renderer caps the instance-uniform buffer
// at 4096 slots for the whole scene (about 50 NPCs of ~20 meshes each).
instance uniform vec4 tint_wear = vec4(1.0, 1.0, 1.0, 0.0);      // rgb tint (linear), a wear
instance uniform vec4 dirt_rgba = vec4(0.0, 0.0, 0.0, 0.0);      // rgb color (linear), a amount
instance uniform vec4 params = vec4(1.4, 0.0, 0.0, 0.0);         // dirt height, patched, beard w.xy
instance uniform vec4 beard_rgbw = vec4(0.0, 0.0, 0.0, 0.0);     // rgb beard color, beard w.z

varying vec3 obj_pos;

float npc_hash(vec3 p) { return fract(sin(dot(p, vec3(12.9898, 78.233, 37.719))) * 43758.5453); }
float npc_noise(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = mix(mix(npc_hash(i), npc_hash(i + vec3(1, 0, 0)), f.x), mix(npc_hash(i + vec3(0, 1, 0)), npc_hash(i + vec3(1, 1, 0)), f.x), f.y);
	float b = mix(mix(npc_hash(i + vec3(0, 0, 1)), npc_hash(i + vec3(1, 0, 1)), f.x), mix(npc_hash(i + vec3(0, 1, 1)), npc_hash(i + vec3(1, 1, 1)), f.x), f.y);
	return mix(a, b, f.z);
}

void vertex() {
	obj_pos = VERTEX;
}

void fragment() {
	vec4 base = use_albedo ? texture(albedo_tex, UV * uv_scale) : vec4(1.0);
	vec3 c = base.rgb * tint_wear.rgb;
	float wear = tint_wear.a;
	float dirt = dirt_rgba.a;
	vec3 dirt_color = dirt_rgba.rgb;
	float dirt_height = params.x;
	float patched = params.y;
	vec3 beard_weights = vec3(params.z, params.w, beard_rgbw.a);
	if (use_heraldry) {
		vec2 huv = vec2(0.5 - obj_pos.x / 0.40, 1.0 - (obj_pos.y - 0.62) / 0.82);
		huv.x = obj_pos.z < 0.0 ? 1.0 - huv.x : huv.x;
		c = texture(heraldry_tex, clamp(huv, vec2(0.02), vec2(0.98))).rgb;
	}
	float n_fine = 0.6 * npc_noise(obj_pos * 24.0) + 0.4 * npc_noise(obj_pos * 70.0);
	float n_coarse = npc_hash(floor(obj_pos * 7.0) + 3.1);
	float lum = dot(c, vec3(0.333));
	c = mix(c, vec3(lum) * 1.12 + 0.02, wear * 0.42);
	c *= 1.0 - wear * 0.16 * n_fine;
	if (patched > 0.5 && n_coarse > 0.86) {
		c *= vec3(0.78, 0.74, 0.70);
	}
	float grime = dirt * smoothstep(dirt_height, dirt_height * 0.25, obj_pos.y) * smoothstep(0.25, 0.75, n_fine);
	c = mix(c, dirt_color, clamp(grime, 0.0, 1.0) * 0.8);
	if (use_beard) {
		vec3 bm = texture(beard_mask, UV).rgb;
		float ba = clamp(dot(bm, beard_weights), 0.0, 1.0);
		float bg = npc_hash(vec3(floor(UV * 1400.0), 0.0));
		ba *= smoothstep(0.2, 0.75, 0.55 * bg + 0.6 * ba);
		c = mix(c, beard_rgbw.rgb, ba * 0.92);
	}
	ALBEDO = c;
	ROUGHNESS = roughness_value;
	if (alpha_scissor > 0.0) {
		ALPHA = base.a;
		ALPHA_SCISSOR_THRESHOLD = alpha_scissor;
	}
}
