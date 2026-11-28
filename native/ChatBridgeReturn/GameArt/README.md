# 官方窗口素材

这三个运行资源来自本机游戏随附的 data/Mods/SampleAddons/SampleReactionHandler/Textures/MainFrame，用于游戏内窗口的九宫格边框。生成器移除编辑器 sourceFile 引用，只嵌入运行时所需的 XDB 和纹理 BIN；不会依赖玩家另外安装示例插件或开发文档。

拖动实现依据游戏随附 data/Mods/Docs/ModdingDocuments.zip 中的 FunctionWidgetDNDRegisterGeneric、EventWidgetDNDPickAttempt、EventWidgetDNDDragTo、EventWidgetDNDDropAttempt、EventWidgetDNDDragCancelled、FunctionCommonGetPosConverterParams 文档，并核对当前已安装社区 LibDnD.lua 的像素与虚拟坐标换算。这里只使用游戏正式 API，未引入第三方拖动库。

Lua 夹具验证拖动、取消、保存、界面缩放和阅读布局逻辑；真实游戏渲染和鼠标命中仍需实机确认。
