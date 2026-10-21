Includes = {
}
VertexStruct VS_INPUT
{
    float4 vPosition : POSITION;
    float2 vTexCoord : TEXCOORD0;
};
VertexStruct VS_OUTPUT
{
    float4 vPosition : PDX_POSITION;
    float2 vTexCoord0 : TEXCOORD0;
};
ConstantBuffer( 0, 0 )
{
    float4x4 WorldViewProjectionMatrix;
    float4 vFirstColor;
    float4 vSecondColor;
    float CurrentState;
};
VertexShader = {
    MainCode VertexShader
    [[
        VS_OUTPUT main(const VS_INPUT v) {
            VS_OUTPUT Out;
            Out.vPosition = mul(WorldViewProjectionMatrix, v.vPosition);
            Out.vTexCoord0 = v.vTexCoord;
            Out.vTexCoord0.y = 1.f - Out.vTexCoord0.y;
            return Out;
        }
    ]]
}
PixelShader = {
    MainCode PixelColor
    [[
        float4 main(VS_OUTPUT v) : PDX_COLOR {
            
            float2 size = 1.f / max(float2(abs(ddx(v.vTexCoord0.x)), abs(ddy(v.vTexCoord0.y))), float2(0.000001f, 0.000001f));
            float2 p = v.vTexCoord0 * size;
            float logicalHeight = vSecondColor.z > 0.5f ? 4.f : (vSecondColor.y < 0.25f ? 20.f : (vSecondColor.y < 0.75f ? 132.f : 804.f));
            float radius = size.y / logicalHeight;
            float2 inset = float2(2.f, 2.f) * radius;
            float2 a = float2(inset.x, size.y * 0.5f);
            float2 b = float2(size.x - inset.x, inset.y + CurrentState * (size.y - 2.f * inset.y));
            float2 d = b - a;
            float t = saturate(dot(p - a, d) / max(dot(d, d), 0.000001f));
            float distance = length(p - (a + t * d));
            float feather = min(max(fwidth(distance) * 0.5f, 0.5f), radius);
            float4 color = vFirstColor;
            color.a *= 1.f - smoothstep(radius - feather, radius + feather, distance);
            return color;
        }
    ]]
}
BlendState BlendState
{
    BlendEnable = yes
    SourceBlend = "SRC_ALPHA"
    DestBlend = "INV_SRC_ALPHA"
}
Effect Color
{
    VertexShader = "VertexShader"
    PixelShader = "PixelColor"
}
Effect Texture
{
    VertexShader = "VertexShader"
    PixelShader = "PixelColor"
}
