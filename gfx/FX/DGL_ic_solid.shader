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
            return vFirstColor;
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
