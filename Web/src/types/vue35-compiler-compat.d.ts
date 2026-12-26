/**
 * Vue 3.5.47 编译器与类型声明的兼容补齐。
 *
 * 现象：@vue/compiler-sfc@3.5.47 编译 defineModel 时会从 'vue' 导入
 * `mergeModels` 并生成 `_useModel<ValueType>(__props, "modelValue")`。
 * 运行时 'vue' 确实导出 mergeModels，但 @vue/runtime-core@3.5.47 的 .d.ts
 * 未导出 mergeModels，且 useModel 仅声明 5 个泛型参数（首参为 PropertyKey）。
 *
 * 处理：仅做类型层模块增强，不改动任何运行时行为；不通过 any/宽松编译选项掩盖真实错误。
 */
import 'vue';

declare module 'vue' {
  export function mergeModels<A extends any[], B extends any[]>(a: A, b: B): [...A, ...B];
  export function mergeModels<A extends Record<string, any>, B extends Record<string, any>>(a: A, b: B): A & B;

  export function useModel<T>(
    props: Record<string, any>,
    name: PropertyKey,
    options?: Record<string, any>,
  ): import('vue').Ref<T>;
}

declare global {
  interface Window {
    $changeLang?: (lang: string) => void;
  }
}
