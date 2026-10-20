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
            float2 a = float2(0.f, size.y * 0.5f);
            float2 b = float2(size.x * vSecondColor.x, CurrentState * size.y);
            float2 d = b - a;
            float t = saturate(dot(p - a, d) / max(dot(d, d), 0.000001f));
            float distance = length(p - (a + t * d));
            float4 color = vFirstColor;
            color.a *= 1.f - smoothstep(0.55f, 1.25f, distance);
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
