using System;
using System.IO;
using UnityEngine;

namespace FloodEvac.Visualization.UnityViewer.Runtime
{
    public static class JsonFileLoader
    {
        public static T LoadObject<T>(string path)
        {
            var text = File.ReadAllText(path);
            return JsonUtility.FromJson<T>(text);
        }

        public static T[] LoadArray<T>(string path)
        {
            var text = File.ReadAllText(path);
            var wrapped = "{\"items\":" + text + "}";
            return JsonUtility.FromJson<ArrayWrapper<T>>(wrapped).items;
        }

        [Serializable]
        private sealed class ArrayWrapper<T>
        {
            public T[] items = Array.Empty<T>();
        }
    }
}
