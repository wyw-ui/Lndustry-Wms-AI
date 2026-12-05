// Wms.Application 全局隐式引用
// 说明：框架各工程通过 GlobalUsings 统一引入常用命名空间，业务代码里就不用再重复 using。

// Admin.NET.Core：实体基类、SqlSugar 仓储、分页扩展、错误码、工具类……
global using Admin.NET.Core;

// WMS 通用 CRUD 基类所在命名空间（Admin.NET.Core/Service/WmsCrud/，与代码生成模块同级）：
// WmsCrudService / WmsHardCrudService / WmsPageInput / MapPageTo 都在这里，
// 引入本行后 Wms.Application 内的子类服务与 PageInput 无需逐文件 using。
global using Admin.NET.Core.Service;

// Furion 核心：App / Oops（异常与提示）/ 配置读取
global using Furion;

// Furion 依赖注入：ITransient（每次请求新建实例）
global using Furion.DependencyInjection;

// Furion 动态接口：实现该接口即可自动暴露 Web API，无需手写 Controller
global using Furion.DynamicApiController;

// Furion 友好异常：Oops.Oh("中文提示") 抛出带提示信息的业务异常
global using Furion.FriendlyException;

// ASP.NET Core 常用特性
global using Microsoft.AspNetCore.Authorization;
global using Microsoft.AspNetCore.Mvc;

// 依赖注入容器扩展（IServiceCollection / IServiceScopeFactory）
global using Microsoft.Extensions.DependencyInjection;

// 枚举上的 [Description]（枚举转字典时作为显示文本）
global using System.ComponentModel;

// 数据校验特性：[Required] / [MaxLength]
global using System.ComponentModel.DataAnnotations;

// Mapster 对象映射：input.Adapt<Entity>()
global using Mapster;

// SqlSugar ORM：[SugarTable] / [SugarColumn] / [Navigate] / [SugarIndex] 等实体特性与查询扩展
global using SqlSugar;

// 数据校验、异常等基础命名空间
global using System;
global using System.Collections.Generic;
global using System.Linq;
global using System.Reflection;
global using System.Threading.Tasks;
