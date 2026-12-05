namespace Wms.Application;

/// <summary>
/// WMS 事务边界统一入口：把「开事务 → 执行 → 提交 / 失败回滚」样板收敛到一处，
/// 供多个服务复用，避免各服务手写 BeginTran/CommitTran/RollbackTran 时遗漏回滚、
/// 或出现「校验在事务外、写在事务内」造成的状态漂移。
/// 【约束】只在事务最外层调用；被委托的核心方法（如 VoidCoreAsync）内部不得再开事务，
///   各仓储共享同一 ISqlSugarClient 实例，故核心方法内的写操作自动纳入本事务。
/// </summary>
public static class WmsDbScope
{
    /// <summary>在事务内执行有返回值的操作，异常时整体回滚并原样上抛</summary>
    public static async Task<T> RunAsync<T>(ISqlSugarClient db, Func<Task<T>> action)
    {
        ArgumentNullException.ThrowIfNull(db);
        ArgumentNullException.ThrowIfNull(action);

        // 【嵌套护栏】同一连接已在事务中时直接执行，避免二次 BeginTran / CommitTran
        //   提前释放外层事务，导致「前置移库已落库、原出入库任务被回滚」的半成品状态。
        if (!db.Ado.IsNoTran()) return await action();

        db.Ado.BeginTran();
        try
        {
            var result = await action();
            db.Ado.CommitTran();
            return result;
        }
        catch
        {
            db.Ado.RollbackTran();
            throw;
        }
    }

    /// <summary>在事务内执行无返回值的操作，异常时整体回滚并原样上抛</summary>
    public static async Task RunAsync(ISqlSugarClient db, Func<Task> action)
    {
        await RunAsync<object?>(db, async () =>
        {
            await action();
            return null;
        });
    }
}
